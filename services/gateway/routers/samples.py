"""
样本管理路由：上传、列表、详情、删除、标签管理、按标签搜索。
文件上传流程：
  图像 → MinIO raw-data → DB status=ready
  标准 mp4 → MinIO raw-data → DB status=ready
  非标准视频 → 上传原始 → DB status=preprocessing → BackgroundTask 转码 → 更新 processed_path + status=ready
  雷达 → MinIO raw-data → DB status=uploaded（需手动触发预处理）
"""
import logging
import tempfile
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from PIL import Image
from pydantic import BaseModel
from sqlalchemy import delete, select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

import storage
import video_utils
from database import AsyncSessionLocal, get_db
from models import Annotation, Sample, SampleTag
from response import err, ok
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/samples")


# ── 内部辅助 ─────────────────────────────────────────────────────────────

def _now_parts() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y"), now.strftime("%m")


def _thumbnail_url(sample: Sample) -> Optional[str]:
    if sample.modality == "image":
        path = sample.raw_path
    elif sample.modality == "radar" and sample.processed_path:
        path = sample.processed_path
    else:
        return None
    return f"{settings.gateway_public_url}/api/files/thumbnail?path={path}&width=200"


def _sample_to_dict(sample: Sample) -> dict:
    return {
        "id": str(sample.id),
        "name": sample.name,
        "modality": sample.modality,
        "status": sample.status,
        "raw_path": sample.raw_path,
        "processed_path": sample.processed_path,
        "file_size": sample.file_size,
        "width": sample.width,
        "height": sample.height,
        "duration_ms": sample.duration_ms,
        "thumbnail_url": _thumbnail_url(sample),
        "created_at": sample.created_at.isoformat() if sample.created_at else None,
    }


async def _transcode_video_bg(sample_id: str, tmp_input: str, year: str, month: str) -> None:
    """后台任务：转码非标准视频并更新 DB。"""
    tmp_output = tmp_input + "_h264.mp4"
    try:
        success = await video_utils.transcode_to_h264(tmp_input, tmp_output)
        if not success:
            logger.error("视频转码失败 sample_id=%s", sample_id)
            return

        object_name = f"{year}/{month}/{sample_id}.mp4"
        await storage.upload_file_path(storage.BUCKET_RAW, object_name, tmp_output, "video/mp4")
        processed_path = f"raw-data/{object_name}"

        async with AsyncSessionLocal() as session:
            sample = await session.get(Sample, uuid.UUID(sample_id))
            if sample:
                sample.processed_path = processed_path
                sample.status = "ready"
                sample.updated_at = datetime.now(timezone.utc)
                await session.commit()

        logger.info("视频转码完成 sample_id=%s → %s", sample_id, processed_path)
    except Exception as e:
        logger.error("视频后台转码异常 sample_id=%s: %s", sample_id, e)
    finally:
        Path(tmp_input).unlink(missing_ok=True)
        Path(tmp_output).unlink(missing_ok=True)


# ── 上传 ─────────────────────────────────────────────────────────────────

@router.post("/upload")
async def upload_sample(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    modality: str = Form(...),
    name: str = Form(None),
    db: AsyncSession = Depends(get_db),
):
    if modality not in ("image", "video", "radar"):
        return err(4001, "modality 必须为 image / video / radar")

    content = await file.read()
    if not content:
        return err(4002, "文件内容为空")

    file_name = name or file.filename or "unknown"
    file_ext = Path(file.filename or "").suffix.lower() or ".bin"
    sample_id = uuid.uuid4()
    year, month = _now_parts()

    width = height = duration_ms = None
    processed_path = None
    tmp_path = None

    # ── 图像 ──
    if modality == "image":
        try:
            img = Image.open(BytesIO(content))
            width, height = img.size
        except Exception:
            pass
        object_name = f"{year}/{month}/{sample_id}{file_ext}"
        await storage.upload_bytes(storage.BUCKET_RAW, object_name, content, file.content_type or "image/jpeg")
        raw_path = f"raw-data/{object_name}"
        status = "ready"

    # ── 视频 ──
    elif modality == "video":
        # 写临时文件供 ffprobe 读取
        with tempfile.NamedTemporaryFile(suffix=file_ext, delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        probe = await video_utils.probe_video(tmp_path)
        width, height, duration_ms = video_utils.get_video_dimensions(probe)
        is_standard = video_utils.is_h264_mp4(probe)

        object_name = f"{year}/{month}/{sample_id}{file_ext}"
        await storage.upload_bytes(storage.BUCKET_RAW, object_name, content, file.content_type or "video/mp4")
        raw_path = f"raw-data/{object_name}"

        if is_standard:
            Path(tmp_path).unlink(missing_ok=True)
            tmp_path = None
            status = "ready"
        else:
            # tmp_path 留给后台任务使用
            status = "preprocessing"
            background_tasks.add_task(_transcode_video_bg, str(sample_id), tmp_path, year, month)
            tmp_path = None  # 后台任务负责清理

    # ── 雷达 ──
    else:
        object_name = f"{year}/{month}/{sample_id}{file_ext}"
        await storage.upload_bytes(storage.BUCKET_RAW, object_name, content, file.content_type or "application/octet-stream")
        raw_path = f"raw-data/{object_name}"
        status = "uploaded"

    sample = Sample(
        id=sample_id,
        name=file_name,
        modality=modality,
        raw_path=raw_path,
        processed_path=processed_path,
        file_size=len(content),
        width=width,
        height=height,
        duration_ms=duration_ms,
        status=status,
    )
    db.add(sample)
    await db.commit()
    await db.refresh(sample)

    return ok({"sample_id": str(sample_id), "raw_path": raw_path, "status": status})


# ── 列表 ─────────────────────────────────────────────────────────────────

@router.get("")
async def list_samples(
    modality: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    conditions = []
    if modality:
        conditions.append(Sample.modality == modality)
    if status:
        conditions.append(Sample.status == status)

    q = select(Sample)
    if conditions:
        q = q.where(and_(*conditions))
    q = q.order_by(Sample.created_at.desc())

    total_q = select(Sample)
    if conditions:
        total_q = total_q.where(and_(*conditions))

    total = len((await db.execute(total_q)).scalars().all())
    samples = (await db.execute(q.offset((page - 1) * page_size).limit(page_size))).scalars().all()

    return ok({
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_sample_to_dict(s) for s in samples],
    })


# ── 按标签搜索（必须在 /{sample_id} 之前注册）────────────────────────────

@router.get("/search")
async def search_samples(
    tags: str = "",
    modality: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    # 找出包含所有指定标签的 sample_id
    if tag_list:
        tag_subq = (
            select(SampleTag.sample_id)
            .where(SampleTag.tag.in_(tag_list))
            .group_by(SampleTag.sample_id)
        )
        tag_ids = (await db.execute(tag_subq)).scalars().all()
        if not tag_ids:
            return ok({"total": 0, "page": page, "page_size": page_size, "items": []})
        conditions = [Sample.id.in_(tag_ids)]
    else:
        conditions = []

    if modality:
        conditions.append(Sample.modality == modality)

    q = select(Sample)
    if conditions:
        q = q.where(and_(*conditions))
    q = q.order_by(Sample.created_at.desc())

    all_rows = (await db.execute(q)).scalars().all()
    total = len(all_rows)
    items = all_rows[(page - 1) * page_size: page * page_size]

    return ok({
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_sample_to_dict(s) for s in items],
    })


# ── 详情 ─────────────────────────────────────────────────────────────────

@router.get("/{sample_id}")
async def get_sample(sample_id: str, db: AsyncSession = Depends(get_db)):
    try:
        sid = uuid.UUID(sample_id)
    except ValueError:
        return err(4003, "sample_id 格式无效")

    sample = await db.get(Sample, sid)
    if not sample:
        return err(4404, "样本不存在", status_code=404)

    tags_result = await db.execute(select(SampleTag).where(SampleTag.sample_id == sid))
    tags = [row.tag for row in tags_result.scalars().all()]

    ann_result = await db.execute(
        select(Annotation).where(Annotation.sample_id == sid).order_by(Annotation.created_at.desc())
    )
    annotations = [
        {
            "id": str(a.id),
            "annotation_type": a.annotation_type,
            "annotator": a.annotator,
            "labels_summary": a.labels_summary,
            "is_reviewed": a.is_reviewed,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in ann_result.scalars().all()
    ]

    data = _sample_to_dict(sample)
    data["radar_meta"] = sample.radar_meta
    data["tags"] = tags
    data["annotations"] = annotations
    return ok(data)


# ── 删除 ─────────────────────────────────────────────────────────────────

@router.delete("/{sample_id}")
async def delete_sample(sample_id: str, db: AsyncSession = Depends(get_db)):
    try:
        sid = uuid.UUID(sample_id)
    except ValueError:
        return err(4003, "sample_id 格式无效")

    sample = await db.get(Sample, sid)
    if not sample:
        return err(4404, "样本不存在", status_code=404)

    # 删除 MinIO 文件（允许失败）
    if sample.raw_path:
        parts = sample.raw_path.split("/", 1)
        if len(parts) == 2:
            await storage.delete_object(parts[0], parts[1])
    if sample.processed_path:
        parts = sample.processed_path.split("/", 1)
        if len(parts) == 2:
            await storage.delete_object(parts[0], parts[1])

    await db.delete(sample)
    await db.commit()
    return ok()


# ── 标签管理 ─────────────────────────────────────────────────────────────

class TagsBody(BaseModel):
    tags: list[str]


@router.post("/{sample_id}/tags")
async def add_tags(sample_id: str, body: TagsBody, db: AsyncSession = Depends(get_db)):
    try:
        sid = uuid.UUID(sample_id)
    except ValueError:
        return err(4003, "sample_id 格式无效")

    sample = await db.get(Sample, sid)
    if not sample:
        return err(4404, "样本不存在", status_code=404)

    existing = (
        await db.execute(select(SampleTag.tag).where(SampleTag.sample_id == sid))
    ).scalars().all()
    existing_set = set(existing)

    added = []
    for tag in body.tags:
        tag = tag.strip()
        if tag and tag not in existing_set:
            db.add(SampleTag(sample_id=sid, tag=tag, tag_source="manual"))
            added.append(tag)

    await db.commit()
    return ok({"added": added})


@router.delete("/{sample_id}/tags")
async def remove_tags(sample_id: str, body: TagsBody, db: AsyncSession = Depends(get_db)):
    try:
        sid = uuid.UUID(sample_id)
    except ValueError:
        return err(4003, "sample_id 格式无效")

    sample = await db.get(Sample, sid)
    if not sample:
        return err(4404, "样本不存在", status_code=404)

    await db.execute(
        delete(SampleTag).where(
            and_(SampleTag.sample_id == sid, SampleTag.tag.in_(body.tags))
        )
    )
    await db.commit()
    return ok()
