"""
模型部署与推理路由。
POST /api/training/deploy
GET  /api/training/deploy/{instance_id}
POST /api/training/deploy/{instance_id}/stop
POST /api/training/infer/{instance_name}
GET  /api/training/models
PATCH /api/training/models/{artifact_id}
GET  /api/training/experiments
"""
import asyncio
import io
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, UploadFile, File
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

import deployer
import storage
from config import settings
from database import get_db, AsyncSessionLocal
from models import ModelArtifact, DeploymentInstance, TrainingJob, ModelConfig
from response import ok, err

logger = logging.getLogger(__name__)
router = APIRouter()


class DeployRequest(BaseModel):
    model_artifact_id: str
    instance_name: str


class UpdateArtifactRequest(BaseModel):
    status: str   # developing | testing | production | archived


@router.post("/api/training/deploy")
async def deploy_model(req: DeployRequest, db: AsyncSession = Depends(get_db)):
    art_result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == req.model_artifact_id)
    )
    artifact = art_result.scalar_one_or_none()
    if not artifact:
        return err(4040, "模型产物不存在")

    # 检查实例名唯一性
    exist = await db.execute(
        select(DeploymentInstance).where(DeploymentInstance.name == req.instance_name)
    )
    if exist.scalar_one_or_none():
        return err(4091, f"实例名 '{req.instance_name}' 已存在")

    # 分配宿主机端口
    ports_result = await db.execute(
        select(DeploymentInstance.host_port).where(
            DeploymentInstance.status.in_(["starting", "running"])
        )
    )
    used_ports = [r[0] for r in ports_result.all() if r[0]]
    host_port = deployer.get_next_host_port(used_ports)

    # 写 DB 记录（先写再启动容器，gateway 可感知）
    endpoint_path = f"/api/training/infer/{req.instance_name}"
    instance = DeploymentInstance(
        model_artifact_id=artifact.id,
        name=req.instance_name,
        endpoint_path=endpoint_path,
        status="starting",
        host_port=host_port,
        started_at=datetime.now(timezone.utc),
    )
    db.add(instance)
    await db.flush()
    instance_id = str(instance.id)
    await db.commit()

    # 后台启动容器
    async def _start():
        async with AsyncSessionLocal() as db2:
            try:
                container_id = await asyncio.to_thread(
                    deployer.start_inference_container,
                    artifact.model_path,
                    req.instance_name,
                    host_port,
                    artifact.artifact_type,
                )
                inst = (await db2.execute(
                    select(DeploymentInstance).where(DeploymentInstance.id == instance_id)
                )).scalar_one()
                inst.container_id = container_id
                inst.status = "running"
                await db2.commit()
            except Exception as e:
                logger.error(f"启动推理容器失败: {e}")
                inst = (await db2.execute(
                    select(DeploymentInstance).where(DeploymentInstance.id == instance_id)
                )).scalar_one()
                inst.status = "error"
                await db2.commit()

    asyncio.create_task(_start())

    return ok({
        "instance_id": instance_id,
        "endpoint_path": endpoint_path,
        "host_port": host_port,
        "status": "starting",
    })


@router.get("/api/training/deploy/{instance_id}")
async def get_deploy(instance_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(DeploymentInstance).where(DeploymentInstance.id == instance_id)
    )
    inst = result.scalar_one_or_none()
    if not inst:
        return err(4040, "部署实例不存在")
    return ok({
        "status": inst.status,
        "endpoint_path": inst.endpoint_path,
        "host_port": inst.host_port,
    })


@router.post("/api/training/deploy/{instance_id}/stop")
async def stop_deploy(instance_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(DeploymentInstance).where(DeploymentInstance.id == instance_id)
    )
    inst = result.scalar_one_or_none()
    if not inst:
        return err(4040, "部署实例不存在")

    if inst.container_id:
        await asyncio.to_thread(deployer.stop_inference_container, inst.container_id)

    inst.status = "stopped"
    await db.commit()
    return ok({"message": "已停止"})


@router.post("/api/training/infer/{instance_name}")
async def infer(instance_name: str, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(DeploymentInstance).where(
            DeploymentInstance.name == instance_name,
            DeploymentInstance.status == "running",
        )
    )
    inst = result.scalar_one_or_none()
    if not inst:
        return err(4040, f"推理实例 '{instance_name}' 不存在或未运行")

    # 转发到推理容器
    infer_url = f"http://{settings.docker_host_addr}:{inst.host_port}/predict"
    content = await file.read()
    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            infer_url,
            files={"file": (file.filename, content, file.content_type)},
        )
        resp.raise_for_status()
    elapsed_ms = round((time.perf_counter() - start) * 1000)

    result_data = resp.json()
    result_data["inference_time_ms"] = elapsed_ms
    return ok(result_data)


@router.get("/api/training/models")
async def list_models(
    status: str | None = None,
    task_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    query = select(ModelArtifact)
    if status:
        query = query.where(ModelArtifact.status == status)
    total_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = total_result.scalar()

    query = query.order_by(ModelArtifact.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    artifacts = result.scalars().all()

    items = []
    for a in artifacts:
        items.append({
            "id": str(a.id),
            "name": a.name,
            "version": a.version,
            "artifact_type": a.artifact_type,
            "status": a.status,
            "file_size_mb": a.file_size_mb,
            "eval_metrics": a.eval_metrics,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        })
    return ok({"total": total, "page": page, "page_size": page_size, "items": items})


@router.patch("/api/training/models/{artifact_id}")
async def update_model_status(
    artifact_id: str, req: UpdateArtifactRequest, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    if not artifact:
        return err(4040, "模型产物不存在")
    artifact.status = req.status
    await db.commit()
    return ok({"status": artifact.status})


@router.get("/api/training/experiments")
async def list_experiments(
    experiment_name: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    query = select(TrainingJob)
    if experiment_name:
        # MLflow experiment name 不存在 job 表里，简化为按 mlflow_experiment_id 过滤
        pass
    total_result = await db.execute(select(func.count()).select_from(TrainingJob))
    total = total_result.scalar()

    result = await db.execute(
        query.order_by(TrainingJob.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    jobs = result.scalars().all()

    items = []
    for job in jobs:
        cfg_result = await db.execute(
            select(ModelConfig).where(ModelConfig.id == job.model_config_id)
        )
        cfg = cfg_result.scalar_one_or_none()
        items.append({
            "run_id": job.mlflow_run_id,
            "job_id": str(job.id),
            "config": {
                "backbone": cfg.backbone if cfg else None,
                "lr": (cfg.hyperparams or {}).get("lr") if cfg else None,
            },
            "metrics": job.best_metric or {},
            "status": job.status,
            "created_at": job.created_at.isoformat() if job.created_at else None,
        })
    return ok({"total": total, "page": page, "page_size": page_size, "items": items})
