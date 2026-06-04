"""
训练任务路由。
POST /api/training/jobs         启动训练
GET  /api/training/jobs/{id}    查询详情
POST /api/training/jobs/{id}/stop  停止训练
WS   /api/training/jobs/{id}/log   实时日志
"""
import asyncio
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import mlflow
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import storage
import trainer
from config import settings
from database import get_db, AsyncSessionLocal
from models import ModelConfig, DatasetVersion, TrainingJob, ModelArtifact
from response import ok, err

logger = logging.getLogger(__name__)
router = APIRouter()


class StartJobRequest(BaseModel):
    model_config_id: str
    dataset_version_id: str
    experiment_name: str = "default"


async def _on_finish(job_id: str, event: str, payload, best_metric):
    """训练过程回调：更新 DB 状态、上传模型、注册 MLflow。"""
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(TrainingJob).where(TrainingJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            return

        if event == "pid_update":
            job.process_pid = payload
            await db.commit()
            return

        # event == "completed" | "failed"
        job.status = "completed" if event == "completed" else "failed"
        job.finished_at = datetime.now(timezone.utc)
        job.best_metric = best_metric or {}

        model_path_minio = None
        if event == "completed" and payload and Path(str(payload)).exists():
            # 上传模型到 MinIO
            now = datetime.now(timezone.utc)
            obj_name = f"{now.year}/{now.month:02d}/{job_id}_model.pt"
            await storage.upload_file(storage.BUCKET_MODELS, obj_name, str(payload))
            model_path_minio = f"{storage.BUCKET_MODELS}/{obj_name}"
            size_mb = await storage.get_object_size_mb(storage.BUCKET_MODELS, obj_name)

            # 写 model_artifacts 记录
            cfg_result = await db.execute(
                select(ModelConfig).where(ModelConfig.id == job.model_config_id)
            )
            cfg = cfg_result.scalar_one_or_none()
            artifact = ModelArtifact(
                training_job_id=job.id,
                name=cfg.name if cfg else "model",
                version="v1",
                artifact_type="pytorch",
                model_path=model_path_minio,
                file_size_mb=size_mb,
                eval_metrics=best_metric or {},
                status="developing",
            )
            db.add(artifact)

        await db.commit()

        # 广播完成状态
        await trainer.broadcast(job_id, {
            "type": "status",
            "status": job.status,
            "best_metric": best_metric or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })


@router.post("/api/training/jobs")
async def start_job(req: StartJobRequest, db: AsyncSession = Depends(get_db)):
    cfg_result = await db.execute(select(ModelConfig).where(ModelConfig.id == req.model_config_id))
    cfg = cfg_result.scalar_one_or_none()
    if not cfg:
        return err(4040, "模型配置不存在")

    ver_result = await db.execute(
        select(DatasetVersion).where(DatasetVersion.id == req.dataset_version_id)
    )
    ver = ver_result.scalar_one_or_none()
    if not ver:
        return err(4040, "数据集版本不存在")
    if ver.export_status != "completed" or not ver.export_path:
        return err(4001, "数据集尚未完成导出，无法启动训练")

    # 创建 MLflow run
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    experiment = mlflow.set_experiment(req.experiment_name)
    with mlflow.start_run(experiment_id=experiment.experiment_id) as run:
        mlflow_run_id = run.info.run_id
        mlflow_exp_id = experiment.experiment_id
        mlflow.log_params({
            "backbone": cfg.backbone,
            "task_type": cfg.task_type,
            "num_classes": cfg.num_classes,
            **cfg.hyperparams,
        })

    job = TrainingJob(
        model_config_id=cfg.id,
        dataset_version_id=ver.id,
        mlflow_run_id=mlflow_run_id,
        mlflow_experiment_id=mlflow_exp_id,
        status="pending",
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.flush()
    job_id = str(job.id)
    await db.commit()

    # 后台执行训练
    async def _run():
        tmp_dir = Path(tempfile.mkdtemp(prefix=f"train_{job_id[:8]}_"))
        dataset_dir = tmp_dir / "dataset"
        output_dir = tmp_dir / "output"
        output_dir.mkdir(parents=True, exist_ok=True)

        async with AsyncSessionLocal() as db2:
            job2 = (await db2.execute(select(TrainingJob).where(TrainingJob.id == job_id))).scalar_one()
            job2.status = "running"
            await db2.commit()

        try:
            await trainer.download_and_extract_dataset(ver.export_path, dataset_dir)
            await trainer.run_training(
                job_id=job_id,
                backbone=cfg.backbone,
                dataset_dir=dataset_dir,
                config={"hyperparams": cfg.hyperparams,
                        "training_strategy": cfg.training_strategy,
                        "num_classes": cfg.num_classes},
                mlflow_run_id=mlflow_run_id,
                output_dir=output_dir,
                on_finish=_on_finish,
            )
        except Exception as e:
            logger.error(f"训练任务 {job_id} 异常: {e}")
            await _on_finish(job_id, "failed", None, None)
        finally:
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)

    asyncio.create_task(_run())

    return ok({"job_id": job_id, "mlflow_run_id": mlflow_run_id, "status": "pending"})


@router.get("/api/training/jobs/{job_id}")
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(TrainingJob).where(TrainingJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        return err(4040, "训练任务不存在")

    cfg_result = await db.execute(select(ModelConfig).where(ModelConfig.id == job.model_config_id))
    cfg = cfg_result.scalar_one_or_none()

    artifacts_result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.training_job_id == job.id)
    )
    artifacts = artifacts_result.scalars().all()

    return ok({
        "id": str(job.id),
        "status": job.status,
        "model_config": {"backbone": cfg.backbone, "task_type": cfg.task_type} if cfg else {},
        "mlflow_run_id": job.mlflow_run_id,
        "best_metric": job.best_metric,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "artifacts": [
            {"id": str(a.id), "artifact_type": a.artifact_type, "model_path": a.model_path}
            for a in artifacts
        ],
    })


@router.post("/api/training/jobs/{job_id}/stop")
async def stop_job(job_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(TrainingJob).where(TrainingJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        return err(4040, "训练任务不存在")
    if job.status not in ("pending", "running"):
        return err(4001, f"任务状态 {job.status}，无法停止")

    if job.process_pid:
        trainer.kill_process(job.process_pid)

    job.status = "stopped"
    job.finished_at = datetime.now(timezone.utc)
    await db.commit()
    return ok({"message": "已发送停止信号"})


@router.websocket("/api/training/jobs/{job_id}/log")
async def job_log_ws(job_id: str, websocket: WebSocket):
    await websocket.accept()
    trainer.register_ws(job_id, websocket)
    try:
        while True:
            # 保持连接，等待服务端推送
            await asyncio.sleep(30)
            await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    finally:
        trainer.unregister_ws(job_id, websocket)
