"""POST /api/augmentation/preview — 单样本预览增强效果。"""
import uuid
import asyncio
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import storage
from database import get_db
from models import Sample, Annotation
from response import ok, err
from operations import get_operation
from image_augmentor import apply_pipeline

router = APIRouter()


class PipelineStep(BaseModel):
    operation: str
    params: dict = {}


class PreviewRequest(BaseModel):
    sample_id: str
    pipeline: list[PipelineStep]


@router.post("/api/augmentation/preview")
async def preview_augmentation(req: PreviewRequest, db: AsyncSession = Depends(get_db)):
    # 查询样本
    result = await db.execute(select(Sample).where(Sample.id == req.sample_id))
    sample = result.scalar_one_or_none()
    if sample is None:
        return err(4040, "样本不存在")

    # 验证操作列表
    for step in req.pipeline:
        if step.operation == "gan_generate":
            return err(4001, "预览接口不支持 GAN 增强操作，请使用批量接口")
        if get_operation(step.operation) is None:
            return err(4001, f"未知的增强操作: {step.operation}")

    # 确定图像路径（雷达用 processed_path，其他用 raw_path）
    if sample.modality == "radar":
        if not sample.processed_path:
            return err(4001, "雷达样本尚未完成预处理，无可用图像")
        image_path = sample.processed_path
    elif sample.modality == "video":
        return err(4001, "视频模态暂不支持预览，请使用批量接口")
    else:
        image_path = sample.raw_path

    # 下载原图
    try:
        image_bytes = await storage.download_from_path(image_path)
    except Exception as e:
        return err(5001, f"下载原始图像失败: {str(e)}", status_code=500)

    # 查询最新标注（用于几何变换时预览变换后坐标效果，但预览仅返回图像 URL）
    ann_result = await db.execute(
        select(Annotation)
        .where(Annotation.sample_id == sample.id)
        .order_by(Annotation.created_at.desc())
        .limit(1)
    )
    annotation = ann_result.scalar_one_or_none()
    annotation_content = annotation.content if annotation else None

    # 执行增强
    try:
        pipeline_cfg = [{"operation": s.operation, "params": s.params} for s in req.pipeline]
        aug_bytes, _, meta = apply_pipeline(
            image_bytes, pipeline_cfg, annotation_content,
            img_w=sample.width, img_h=sample.height
        )
    except Exception as e:
        return err(5001, f"增强处理失败: {str(e)}", status_code=500)

    # 上传预览图到 MinIO inference-results/preview/
    now = datetime.now(timezone.utc)
    preview_obj = f"preview/{now.year}/{now.month:02d}/{uuid.uuid4()}_preview.jpg"
    ext_map = {"JPEG": "image/jpeg", "PNG": "image/png", "TIFF": "image/tiff"}
    content_type = ext_map.get(meta.get("format", "JPEG"), "image/jpeg")
    await storage.upload_bytes(storage.BUCKET_RESULTS, preview_obj, aug_bytes, content_type)

    augmented_url = await storage.get_presigned_url(storage.BUCKET_RESULTS, preview_obj, expires_hours=2)

    # 原图 URL
    bucket, obj = storage.split_path(image_path)
    original_url = await storage.get_presigned_url(bucket, obj, expires_hours=2)

    applied = [s.operation for s in req.pipeline if s.operation != "gan_generate"]
    return ok({
        "original_url": original_url,
        "augmented_url": augmented_url,
        "applied_operations": applied,
    })
