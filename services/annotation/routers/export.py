"""
手动导出标注：将 LS 中所有已完成的 Annotation 同步到平台 DB。
作为 Webhook 的兜底方案（Webhook 漏推或未配置时使用）。

POST /api/annotation/projects/{project_id}/export
"""
import logging
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from label_configs import extract_labels_summary
from label_studio_client import ls_client
from models import Annotation, LabelStudioProject, Sample
from response import err, ok

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/annotation")


class ExportBody(BaseModel):
    include_unreviewed_auto: bool = False


@router.post("/projects/{project_id}/export")
async def export_annotations(
    project_id: str,
    body: ExportBody,
    db: AsyncSession = Depends(get_db),
):
    try:
        pid = uuid.UUID(project_id)
    except ValueError:
        return err(4001, "project_id 格式无效")

    project = await db.scalar(select(LabelStudioProject).where(LabelStudioProject.id == pid))
    if not project:
        return err(4404, "项目不存在", status_code=404)

    # 从 LS 获取所有任务的标注
    try:
        ann_pairs = await ls_client.get_annotations_for_project(project.ls_project_id)
    except httpx.HTTPError as e:
        return err(5001, f"获取 LS 标注失败: {e}", status_code=502)

    exported = skipped = 0
    now = datetime.now(timezone.utc)

    for pair in ann_pairs:
        task = pair["task"]
        ann_data = pair["annotation"]

        ls_annotation_id = ann_data.get("id")
        ls_task_id = task.get("id")
        result = ann_data.get("result", [])

        if not result and not body.include_unreviewed_auto:
            skipped += 1
            continue

        # 反查 sample（by file URL）
        task_file_data = task.get("data", {})
        file_url = task_file_data.get("image") or task_file_data.get("video") or ""
        minio_path = file_url.replace(settings.minio_public_url + "/", "", 1)

        sample = await db.scalar(
            select(Sample).where(
                (Sample.raw_path == minio_path) | (Sample.processed_path == minio_path)
            )
        )
        if not sample:
            skipped += 1
            continue

        # upsert（按 ls_annotation_id 去重）
        existing = await db.scalar(
            select(Annotation).where(Annotation.label_studio_annotation_id == ls_annotation_id)
        )
        annotator_info = ann_data.get("completed_by", {})
        annotator = annotator_info.get("email") or "human"
        labels_summary = extract_labels_summary(result)

        if existing:
            existing.content = result
            existing.labels_summary = labels_summary
            existing.updated_at = now
        else:
            db.add(Annotation(
                sample_id=sample.id,
                label_studio_task_id=ls_task_id,
                label_studio_annotation_id=ls_annotation_id,
                annotator=annotator,
                annotation_type="manual",
                content=result,
                labels_summary=labels_summary,
                is_reviewed=False,
            ))

        sample.status = "annotated"
        sample.updated_at = now
        exported += 1

    await db.commit()
    return ok({"exported_count": exported, "skipped_count": skipped})
