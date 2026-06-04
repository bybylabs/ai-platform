"""
自动标注触发与进度查询：
  POST /api/annotation/projects/{project_id}/auto-annotate
  GET  /api/annotation/auto-annotate/{task_id}
"""
import logging
import uuid
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from label_studio_client import ls_client
from models import LabelStudioProject
from response import err, ok
from task_store import task_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/annotation")

# modality → ML Backend URL
_ML_BACKENDS = {
    "image": lambda: settings.image_annotator_url,
    "video": lambda: settings.video_annotator_url,
    "radar": lambda: settings.radar_annotator_url,
}


class AutoAnnotateBody(BaseModel):
    model_name: str                     # image-annotator / video-annotator / radar-annotator
    confidence_threshold: float = 0.5
    sample_ids: list[str] = []         # 空则对全部任务执行


async def _run_auto_annotate(
    task_id: str,
    ls_project_id: int,
    modality: str,
    ml_backend_url: str,
    confidence_threshold: float,
    filter_urls: set[str],   # 若非空，只处理 URL 在此集合中的任务
) -> None:
    """后台：从 LS 拉取任务 → 调 ML Backend /predict → 写 Prediction 回 LS。"""
    try:
        # 1. 拉取 LS 任务
        tasks = await ls_client.get_tasks(ls_project_id)
        if filter_urls:
            key = "video" if modality == "video" else "image"
            tasks = [t for t in tasks if t.get("data", {}).get(key, "") in filter_urls]

        total = len(tasks)
        task_store.update(task_id, total_count=total)

        if not total:
            task_store.update(task_id, status="completed", progress=1.0)
            return

        # 2. 调用 ML Backend /predict（全量一次）
        ml_tasks = [{"id": t["id"], "data": t.get("data", {})} for t in tasks]
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{ml_backend_url}/predict",
                json={
                    "tasks": ml_tasks,
                    "model_version": "latest",
                    "params": {"confidence_threshold": confidence_threshold},
                },
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])

        # 3. 将预测结果写回 LS 作为 Prediction
        written = 0
        for pred in results:
            ls_task_id = pred.get("id")
            result_items = pred.get("result", [])
            score = pred.get("score", 0.0)
            model_version = pred.get("model_version", "latest")
            if ls_task_id is None or not result_items:
                continue
            try:
                await ls_client.create_prediction(ls_task_id, result_items, score, model_version)
                written += 1
            except Exception as e:
                logger.warning("写入 Prediction 失败 task_id=%s: %s", ls_task_id, e)
            task_store.update(
                task_id,
                annotated_count=written,
                progress=round(written / total, 2),
            )

        task_store.update(task_id, status="completed", progress=1.0, annotated_count=written)
        logger.info("自动标注完成 task_id=%s，写入 %d/%d 条 Prediction", task_id, written, total)

    except Exception as exc:
        logger.error("自动标注失败 task_id=%s: %s", task_id, exc, exc_info=True)
        task_store.update(task_id, status="failed", error=str(exc))


@router.post("/projects/{project_id}/auto-annotate")
async def trigger_auto_annotate(
    project_id: str,
    body: AutoAnnotateBody,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    try:
        pid = uuid.UUID(project_id)
    except ValueError:
        return err(4001, "project_id 格式无效")

    project = await db.scalar(select(LabelStudioProject).where(LabelStudioProject.id == pid))
    if not project:
        return err(4404, "项目不存在", status_code=404)

    modality = project.modality
    ml_url_fn = _ML_BACKENDS.get(modality)
    if not ml_url_fn:
        return err(4002, f"不支持模态 {modality} 的自动标注")

    ml_url = ml_url_fn()

    # 构建过滤 URL 集合（如果指定了 sample_ids）
    filter_urls: set[str] = set()
    if body.sample_ids:
        from models import Sample
        from sqlalchemy import select as sa_select
        sids = []
        for s in body.sample_ids:
            try:
                sids.append(uuid.UUID(s))
            except ValueError:
                pass
        samples = (await db.execute(sa_select(Sample).where(Sample.id.in_(sids)))).scalars().all()
        for s in samples:
            path = s.processed_path if modality == "radar" else s.raw_path
            if path:
                filter_urls.add(f"{settings.minio_public_url}/{path}")

    # 估算任务数
    try:
        ls_data = await ls_client.get_project(project.ls_project_id)
        estimated = ls_data.get("task_number", 0)
    except Exception:
        estimated = len(body.sample_ids) if body.sample_ids else 0

    task_id = str(uuid.uuid4())
    task_store.create(task_id, project_id, body.model_name, estimated)

    background_tasks.add_task(
        _run_auto_annotate,
        task_id, project.ls_project_id, modality, ml_url,
        body.confidence_threshold, filter_urls,
    )

    return ok({"task_id": task_id, "status": "running", "estimated_count": estimated})


@router.get("/auto-annotate/{task_id}")
async def get_auto_annotate_status(task_id: str):
    task = task_store.get(task_id)
    if not task:
        return err(4404, "任务不存在", status_code=404)
    return ok(task)
