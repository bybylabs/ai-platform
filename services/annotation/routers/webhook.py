"""
Label Studio Webhook 接收器。
LS 在 ANNOTATION_CREATED / ANNOTATION_UPDATED 时 POST 到此接口。
立即返回 200，后台异步写 annotations 表。
"""
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Request
from sqlalchemy import select

from database import AsyncSessionLocal
from label_configs import extract_labels_summary
from models import Annotation, LabelStudioProject, Sample
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/annotation")


async def _persist_annotation(payload: dict) -> None:
    """解析 LS Webhook payload，写 annotations 表，更新 sample status。"""
    action = payload.get("action", "")
    if action not in ("ANNOTATION_CREATED", "ANNOTATION_UPDATED"):
        return

    annotation_data = payload.get("annotation", {})
    task_data = payload.get("task", {})
    project_data = payload.get("project", {})

    ls_annotation_id = annotation_data.get("id")
    ls_task_id = task_data.get("id")
    ls_project_id = project_data.get("id")
    result = annotation_data.get("result", [])

    if not ls_annotation_id or not ls_task_id:
        logger.warning("Webhook payload 缺少必要字段，跳过")
        return

    # 从 task.data 中提取文件 URL，反查 sample
    task_file_data = task_data.get("data", {})
    file_url = task_file_data.get("image") or task_file_data.get("video") or ""
    minio_path = file_url.replace(settings.minio_public_url + "/", "", 1)

    async with AsyncSessionLocal() as session:
        # 1. 找项目（获取 modality）
        project = None
        if ls_project_id:
            project = await session.scalar(
                select(LabelStudioProject).where(LabelStudioProject.ls_project_id == ls_project_id)
            )

        # 2. 找 sample（raw_path 或 processed_path）
        sample = None
        if minio_path:
            sample = await session.scalar(
                select(Sample).where(
                    (Sample.raw_path == minio_path) | (Sample.processed_path == minio_path)
                )
            )

        if not sample:
            logger.warning("Webhook: 找不到对应 sample，url=%s", file_url)
            return

        # 3. 检查 annotation 是否已存在
        existing = await session.scalar(
            select(Annotation).where(Annotation.label_studio_annotation_id == ls_annotation_id)
        )

        annotator_info = annotation_data.get("completed_by", {})
        annotator = annotator_info.get("email") or "human"
        labels_summary = extract_labels_summary(result)
        now = datetime.now(timezone.utc)

        if existing:
            # 更新
            existing.content = result
            existing.labels_summary = labels_summary
            existing.annotator = annotator
            existing.updated_at = now
        else:
            # 新建
            ann = Annotation(
                sample_id=sample.id,
                label_studio_task_id=ls_task_id,
                label_studio_annotation_id=ls_annotation_id,
                annotator=annotator,
                annotation_type="manual",
                content=result,
                labels_summary=labels_summary,
                is_reviewed=False,
            )
            session.add(ann)

        # 4. 更新 sample 状态
        sample.status = "annotated"
        sample.updated_at = now

        await session.commit()
        logger.info(
            "Webhook 写入完成 ls_annotation_id=%s sample_id=%s",
            ls_annotation_id, sample.id,
        )


@router.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    """立即返回 200，后台处理写入。"""
    try:
        payload = await request.json()
    except Exception:
        return {"status": "ok"}  # 即使解析失败也返回 200

    background_tasks.add_task(_persist_annotation, payload)
    return {"status": "ok"}
