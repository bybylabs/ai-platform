"""
标注项目管理：
  GET  /api/annotation/projects
  POST /api/annotation/projects
  POST /api/annotation/projects/{project_id}/import
  GET  /api/annotation/projects/{project_id}/stats
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import AsyncSessionLocal, get_db
from label_configs import build_label_config, extract_labels_summary
from label_studio_client import ls_client
from models import Annotation, LabelStudioProject, Sample
from response import err, ok

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/annotation")


# ── 请求体 ────────────────────────────────────────────────────────────────

class CreateProjectBody(BaseModel):
    dataset_id: Optional[str] = None
    name: str
    modality: str           # image / video / radar
    task_type: str          # detection / classification / segmentation
    classes: list[str]


class ImportBody(BaseModel):
    sample_ids: list[str]


# ── 辅助 ─────────────────────────────────────────────────────────────────

def _project_to_dict(project: LabelStudioProject, ls_data: dict | None = None) -> dict:
    stats = {}
    if ls_data:
        stats = {
            "total": ls_data.get("task_number", 0),
            "annotated": ls_data.get("num_tasks_with_annotations", 0),
            "auto_annotated": 0,  # 需要查 annotations 表，列表接口暂返回 0
        }
    return {
        "project_id": str(project.id),
        "name": project.ls_project_name,
        "modality": project.modality,
        "task_type": project.task_type,
        "classes": project.classes,
        "ls_url": f"{settings.label_studio_public_url}/projects/{project.ls_project_id}/data",
        "stats": stats,
        "created_at": project.created_at.isoformat() if project.created_at else None,
    }


def _make_file_url(sample: Sample) -> str | None:
    """根据模态返回 LS 可访问的文件 URL。"""
    if sample.modality == "radar":
        path = sample.processed_path
        if not path:
            return None  # 雷达未完成预处理，跳过
    else:
        path = sample.raw_path
    return f"{settings.minio_public_url}/{path}"


def _task_data(sample: Sample, url: str) -> dict:
    if sample.modality == "video":
        return {"data": {"video": url}}
    return {"data": {"image": url}}


# ── 路由 ─────────────────────────────────────────────────────────────────

@router.get("/projects")
async def list_projects(
    dataset_id: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    q = select(LabelStudioProject).order_by(LabelStudioProject.created_at.desc())
    if dataset_id:
        try:
            q = q.where(LabelStudioProject.dataset_id == uuid.UUID(dataset_id))
        except ValueError:
            return err(4001, "dataset_id 格式无效")

    all_rows = (await db.execute(q)).scalars().all()
    total = len(all_rows)
    rows = all_rows[(page - 1) * page_size: page * page_size]

    items = []
    for p in rows:
        try:
            ls_data = await ls_client.get_project(p.ls_project_id)
        except Exception:
            ls_data = None
        items.append(_project_to_dict(p, ls_data))

    return ok({"total": total, "page": page, "page_size": page_size, "items": items})


@router.post("/projects")
async def create_project(
    body: CreateProjectBody,
    db: AsyncSession = Depends(get_db),
):
    if body.modality not in ("image", "video", "radar"):
        return err(4001, "modality 必须为 image / video / radar")
    if body.task_type not in ("detection", "classification", "segmentation"):
        return err(4002, "task_type 必须为 detection / classification / segmentation")
    if not body.classes:
        return err(4003, "classes 不能为空")

    label_config = build_label_config(body.modality, body.task_type, body.classes)

    # 在 LS 中创建项目
    try:
        ls_proj = await ls_client.create_project(body.name, label_config)
    except httpx.HTTPError as e:
        return err(5001, f"Label Studio 创建项目失败: {e}", status_code=502)

    ls_project_id = ls_proj["id"]

    # 注册 Webhook（LS 将标注事件推送到本服务）
    webhook_url = f"{settings.annotation_internal_url}/api/annotation/webhook"
    try:
        await ls_client.setup_webhook(ls_project_id, webhook_url)
    except Exception as e:
        logger.warning("Webhook 注册失败（不影响项目创建）: %s", e)

    # 存入 DB
    dataset_id_val = None
    if body.dataset_id:
        try:
            dataset_id_val = uuid.UUID(body.dataset_id)
        except ValueError:
            pass

    project = LabelStudioProject(
        dataset_id=dataset_id_val,
        ls_project_id=ls_project_id,
        ls_project_name=body.name,
        modality=body.modality,
        task_type=body.task_type,
        label_config=label_config,
        classes=body.classes,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)

    return ok({
        "project_id": str(project.id),
        "label_config": label_config,
        "ls_url": f"{settings.label_studio_public_url}/projects/{ls_project_id}/data",
    })


@router.post("/projects/{project_id}/import")
async def import_samples(
    project_id: str,
    body: ImportBody,
    db: AsyncSession = Depends(get_db),
):
    try:
        pid = uuid.UUID(project_id)
    except ValueError:
        return err(4001, "project_id 格式无效")

    project = await db.scalar(select(LabelStudioProject).where(LabelStudioProject.id == pid))
    if not project:
        return err(4404, "项目不存在", status_code=404)

    tasks = []
    skipped = 0
    sample_ids_parsed = []
    for sid_str in body.sample_ids:
        try:
            sample_ids_parsed.append(uuid.UUID(sid_str))
        except ValueError:
            skipped += 1

    samples_result = await db.execute(select(Sample).where(Sample.id.in_(sample_ids_parsed)))
    samples = samples_result.scalars().all()

    for sample in samples:
        url = _make_file_url(sample)
        if not url:
            skipped += 1
            continue
        tasks.append(_task_data(sample, url))

    if not tasks:
        return ok({"imported_count": 0, "skipped_count": skipped + len(body.sample_ids)})

    try:
        await ls_client.import_tasks(project.ls_project_id, tasks)
    except httpx.HTTPError as e:
        return err(5001, f"导入 Label Studio 失败: {e}", status_code=502)

    # 更新 sample 状态为 annotating
    for sample in samples:
        if _make_file_url(sample):
            sample.status = "annotating"
            sample.updated_at = datetime.now(timezone.utc)
    await db.commit()

    return ok({"imported_count": len(tasks), "skipped_count": skipped})


@router.get("/projects/{project_id}/stats")
async def get_project_stats(project_id: str, db: AsyncSession = Depends(get_db)):
    try:
        pid = uuid.UUID(project_id)
    except ValueError:
        return err(4001, "project_id 格式无效")

    project = await db.scalar(select(LabelStudioProject).where(LabelStudioProject.id == pid))
    if not project:
        return err(4404, "项目不存在", status_code=404)

    # 从 LS 获取基础任务统计
    try:
        ls_data = await ls_client.get_project(project.ls_project_id)
        total_tasks = ls_data.get("task_number", 0)
        annotated = ls_data.get("num_tasks_with_annotations", 0)
    except Exception:
        total_tasks = annotated = 0

    # 从 annotations 表统计
    ann_result = await db.execute(
        select(Annotation.annotation_type, Annotation.is_reviewed, Annotation.labels_summary)
    )
    all_anns = ann_result.all()
    auto_annotated = sum(1 for a in all_anns if a.annotation_type == "auto")
    auto_reviewed = sum(1 for a in all_anns if a.annotation_type == "auto" and a.is_reviewed)
    manually_annotated = sum(1 for a in all_anns if a.annotation_type == "manual")

    # 汇总类别分布
    class_dist: dict[str, int] = {}
    for a in all_anns:
        for label, cnt in (a.labels_summary or {}).items():
            class_dist[label] = class_dist.get(label, 0) + cnt

    return ok({
        "total_tasks": total_tasks,
        "annotated": annotated,
        "unannotated": max(0, total_tasks - annotated),
        "auto_annotated": auto_annotated,
        "auto_reviewed": auto_reviewed,
        "manually_annotated": manually_annotated,
        "class_distribution": class_dist,
    })
