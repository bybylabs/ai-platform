"""
POST /api/augmentation/batch  — 批量异步增强
GET  /api/augmentation/batch/{task_id} — 查询进度
"""
import uuid
import asyncio
import copy
import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

import storage
from database import get_db, AsyncSessionLocal
from models import Sample, Annotation, AugmentedSample, DatasetSample
from operations import get_operation
from image_augmentor import apply_pipeline
from video_augmentor import augment_video
from task_store import create_task, get_task, update_task
from response import ok, err
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


# ── 请求/响应模型 ──────────────────────────────────────────────────────────

class PipelineStep(BaseModel):
    operation: str
    params: dict = {}


class BatchSource(BaseModel):
    type: str                        # "samples" | "dataset"
    sample_ids: list[str] | None = None
    dataset_id: str | None = None


class BatchRequest(BaseModel):
    source: BatchSource
    pipeline: list[PipelineStep]
    repeat_count: int = 1
    output_tag: str = ""


# ── 辅助函数 ──────────────────────────────────────────────────────────────

async def _get_source_samples(source: BatchSource, db: AsyncSession) -> list[Sample]:
    """根据 source 类型获取待增强的原始样本列表。"""
    if source.type == "samples":
        if not source.sample_ids:
            return []
        result = await db.execute(
            select(Sample).where(Sample.id.in_(source.sample_ids))
        )
        return result.scalars().all()

    elif source.type == "dataset":
        if not source.dataset_id:
            return []
        # 读取 dataset_samples 表中该数据集的原始样本（augmented_sample_id=null 的记录）
        result = await db.execute(
            select(DatasetSample).where(
                DatasetSample.dataset_id == source.dataset_id,
                DatasetSample.sample_id.isnot(None),
            )
        )
        ds_rows = result.scalars().all()
        if not ds_rows:
            return []
        sample_ids = [row.sample_id for row in ds_rows]
        s_result = await db.execute(select(Sample).where(Sample.id.in_(sample_ids)))
        return s_result.scalars().all()

    return []


async def _get_latest_annotation(sample_id: Any, db: AsyncSession) -> Annotation | None:
    result = await db.execute(
        select(Annotation)
        .where(Annotation.sample_id == sample_id)
        .order_by(Annotation.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def _detect_annotation_handling(pipeline_cfg: list[dict]) -> str:
    """根据流水线判断整体标注处理方式。GAN > transform > copy。"""
    has_transform = False
    for step in pipeline_cfg:
        op = get_operation(step["operation"])
        if op is None:
            continue
        if op.annotation_handling == "none":
            return "none"
        if op.annotation_handling == "transform":
            has_transform = True
    return "transform" if has_transform else "copy"


async def _call_gan_augmentor(image_paths: list[str], style: str, generate_count: int) -> list[str]:
    """调用 gan-augmentor 服务，返回生成的增强样本路径列表。"""
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            f"{settings.gan_augmentor_url}/generate",
            json={"image_paths": image_paths, "style": style, "generate_count": generate_count},
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("data", {}).get("generated_paths", [])


async def _process_single_sample(
    sample: Sample,
    pipeline_cfg: list[dict],
    annotation: Annotation | None,
    annotation_handling: str,
    output_tag: str,
    task_id: str,
) -> int:
    """
    处理单个样本的增强，写入 augmented_samples 表。
    Returns: GAN 生成样本数（需重新标注）
    """
    gan_count = 0
    now = datetime.now(timezone.utc)

    # ── 判断是否有 GAN 步骤 ──────────────────────────────────────────────
    gan_steps = [s for s in pipeline_cfg if s["operation"] == "gan_generate"]
    rule_steps = [s for s in pipeline_cfg if s["operation"] != "gan_generate"]

    # 1. 规则增强部分
    if rule_steps:
        if sample.modality in ("image", "radar"):
            src_path = sample.processed_path if sample.modality == "radar" else sample.raw_path
            if not src_path:
                logger.warning(f"样本 {sample.id} 缺少可用图像路径，跳过")
                return 0

            image_bytes = await storage.download_from_path(src_path)
            ann_content = annotation.content if annotation else None

            aug_bytes, transformed_ann, meta = await asyncio.to_thread(
                apply_pipeline, image_bytes, rule_steps, ann_content,
                sample.width, sample.height
            )
            actual_handling = meta["annotation_handling"]

            # 上传增强图像
            ext = "jpg" if meta["format"] == "JPEG" else meta["format"].lower()
            aug_obj = f"{now.year}/{now.month:02d}/{uuid.uuid4()}_aug.{ext}"
            content_type = f"image/{ext}"
            await storage.upload_bytes(storage.BUCKET_AUGMENTED, aug_obj, aug_bytes, content_type)
            aug_path = f"{storage.BUCKET_AUGMENTED}/{aug_obj}"

            # 确定继承标注
            ann_id = None
            ann_transform = None
            if actual_handling in ("transform", "copy") and annotation:
                ann_id = annotation.id
                if actual_handling == "transform":
                    ann_transform = {"transformed_content": transformed_ann}

            async with AsyncSessionLocal() as db:
                db.add(AugmentedSample(
                    source_sample_id=sample.id,
                    augmented_path=aug_path,
                    augmentation_pipeline=rule_steps,
                    augmentation_type="rule_based",
                    model_name=None,
                    annotation_id=ann_id,
                    annotation_transform=ann_transform,
                    status="ready",
                ))
                await db.commit()

        elif sample.modality == "video":
            image_bytes = await storage.download_from_path(sample.raw_path)
            aug_bytes, _ = await augment_video(image_bytes, rule_steps)

            aug_obj = f"{now.year}/{now.month:02d}/{uuid.uuid4()}_aug.mp4"
            await storage.upload_bytes(storage.BUCKET_AUGMENTED, aug_obj, aug_bytes, "video/mp4")
            aug_path = f"{storage.BUCKET_AUGMENTED}/{aug_obj}"

            # 视频几何变换暂不自动变换标注坐标，直接继承
            ann_id = annotation.id if annotation else None

            async with AsyncSessionLocal() as db:
                db.add(AugmentedSample(
                    source_sample_id=sample.id,
                    augmented_path=aug_path,
                    augmentation_pipeline=rule_steps,
                    augmentation_type="rule_based",
                    annotation_id=ann_id,
                    status="ready",
                ))
                await db.commit()

    # 2. GAN 增强部分
    for gan_step in gan_steps:
        params = gan_step.get("params", {})
        style = params.get("style", "day2night")
        generate_count = params.get("generate_count", 1)

        src_path = sample.processed_path if sample.modality == "radar" else sample.raw_path
        if not src_path:
            continue

        try:
            generated_paths = await _call_gan_augmentor([src_path], style, generate_count)
        except Exception as e:
            logger.warning(f"GAN 增强失败（样本 {sample.id}）: {e}")
            continue

        for gen_path in generated_paths:
            async with AsyncSessionLocal() as db:
                db.add(AugmentedSample(
                    source_sample_id=sample.id,
                    augmented_path=gen_path,
                    augmentation_pipeline=[gan_step],
                    augmentation_type="gan",
                    model_name=style,
                    annotation_id=None,      # GAN 不继承标注
                    status="uploaded",        # 需重新标注
                ))
                await db.commit()
            gan_count += 1

    return gan_count


async def _run_batch_task(
    task_id: str,
    samples: list[Sample],
    pipeline_cfg: list[dict],
    annotation_handling: str,
    repeat_count: int,
    output_tag: str,
):
    """批量增强后台任务。"""
    total_gan = 0
    failed = 0
    generated = 0

    async with AsyncSessionLocal() as db:
        for sample in samples:
            annotation = await _get_latest_annotation(sample.id, db)
            for _ in range(repeat_count):
                try:
                    gan_count = await _process_single_sample(
                        sample, pipeline_cfg, annotation, annotation_handling,
                        output_tag, task_id
                    )
                    generated += 1
                    total_gan += gan_count
                except Exception as e:
                    logger.error(f"样本 {sample.id} 增强失败: {e}")
                    failed += 1
                finally:
                    update_task(task_id,
                                generated_count=generated,
                                failed_count=failed,
                                gan_samples_need_annotation=total_gan)

    update_task(task_id, status="completed")


# ── 路由 ──────────────────────────────────────────────────────────────────

@router.post("/api/augmentation/batch")
async def start_batch(
    req: BatchRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    # 验证操作列表
    for step in req.pipeline:
        if get_operation(step.operation) is None and step.operation != "gan_generate":
            return err(4001, f"未知的增强操作: {step.operation}")

    samples = await _get_source_samples(req.source, db)
    if not samples:
        return err(4001, "未找到可增强的样本")

    total = len(samples) * req.repeat_count
    task = create_task(total)
    pipeline_cfg = [{"operation": s.operation, "params": s.params} for s in req.pipeline]
    annotation_handling = _detect_annotation_handling(pipeline_cfg)

    background_tasks.add_task(
        _run_batch_task,
        task.task_id,
        samples,
        pipeline_cfg,
        annotation_handling,
        req.repeat_count,
        req.output_tag,
    )

    return ok({
        "task_id": task.task_id,
        "status": "running",
        "estimated_count": total,
    })


@router.get("/api/augmentation/batch/{task_id}")
async def get_batch_status(task_id: str):
    task = get_task(task_id)
    if task is None:
        return err(4040, "任务不存在")

    progress = (
        task.generated_count / task.total if task.total > 0 else 0.0
    )
    return ok({
        "status": task.status,
        "progress": round(progress, 4),
        "generated_count": task.generated_count,
        "failed_count": task.failed_count,
        "gan_samples_need_annotation": task.gan_samples_need_annotation,
        "error": task.error,
    })
