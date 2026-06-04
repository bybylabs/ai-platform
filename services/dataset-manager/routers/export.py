"""
数据集导出路由。
POST /api/datasets/{dataset_id}/export    发起导出（异步）
GET  /api/datasets/export/{version_id}   查询导出状态
"""
import asyncio
import logging
import uuid as uuid_mod
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import storage
import export_utils
from database import get_db, AsyncSessionLocal
from models import Dataset, DatasetSample, DatasetVersion, Sample, AugmentedSample, Annotation
from response import ok, err
from task_store import create_task, get_task, update_task

logger = logging.getLogger(__name__)
router = APIRouter()


class ExportRequest(BaseModel):
    format: str = "yolo"                  # yolo | coco
    split_include: list[str] = ["train", "val"]
    version_name: str = "v1.0"


async def _run_export(
    task_id: str,
    dataset_id: str,
    version_id: str,
    fmt: str,
    split_include: list[str],
    version_name: str,
):
    """后台导出任务：查询样本→下载图像→构建 ZIP→上传 MinIO→更新 DB。"""
    async with AsyncSessionLocal() as db:
        try:
            # 查询数据集信息
            ds_result = await db.execute(select(Dataset).where(Dataset.id == dataset_id))
            ds = ds_result.scalar_one_or_none()
            if not ds:
                update_task(task_id, status="failed", error="数据集不存在")
                return

            # 查询在 split_include 中的 dataset_samples
            query = select(DatasetSample).where(
                DatasetSample.dataset_id == dataset_id,
                DatasetSample.split.in_(split_include),
            )
            rows_result = await db.execute(query)
            rows = rows_result.scalars().all()

            if not rows:
                update_task(task_id, status="failed", error="数据集中无符合条件的样本")
                return

            # 构建导出 items（含图像下载）
            items = []
            for row in rows:
                if row.sample_id:
                    s_res = await db.execute(select(Sample).where(Sample.id == row.sample_id))
                    sample = s_res.scalar_one_or_none()
                    if not sample:
                        continue
                    path = sample.processed_path if sample.modality == "radar" else sample.raw_path
                    try:
                        img_bytes = await storage.download_from_path(path)
                    except Exception:
                        img_bytes = None

                    ann_res = await db.execute(
                        select(Annotation).where(Annotation.sample_id == sample.id)
                        .order_by(Annotation.created_at.desc()).limit(1)
                    )
                    annotation = ann_res.scalar_one_or_none()

                    items.append({
                        "split": row.split or "train",
                        "filename": sample.name,
                        "image_bytes": img_bytes,
                        "annotation_content": annotation.content if annotation else None,
                        "width": sample.width,
                        "height": sample.height,
                    })

                elif row.augmented_sample_id:
                    aug_res = await db.execute(
                        select(AugmentedSample).where(AugmentedSample.id == row.augmented_sample_id)
                    )
                    aug = aug_res.scalar_one_or_none()
                    if not aug:
                        continue
                    try:
                        img_bytes = await storage.download_from_path(aug.augmented_path)
                    except Exception:
                        img_bytes = None

                    # 标注内容：优先 annotation_transform.transformed_content
                    ann_content = None
                    if aug.annotation_id:
                        if aug.annotation_transform and "transformed_content" in aug.annotation_transform:
                            ann_content = aug.annotation_transform["transformed_content"]
                        else:
                            ann_res = await db.execute(
                                select(Annotation).where(Annotation.id == aug.annotation_id)
                            )
                            ann = ann_res.scalar_one_or_none()
                            ann_content = ann.content if ann else None

                    filename = aug.augmented_path.split("/")[-1]
                    items.append({
                        "split": row.split or "train",
                        "filename": filename,
                        "image_bytes": img_bytes,
                        "annotation_content": ann_content,
                        "width": None,
                        "height": None,
                    })

            if not items:
                update_task(task_id, status="failed", error="无法获取任何样本数据")
                return

            # 收集类别名
            class_names = export_utils.collect_class_names(items)

            # 构建 ZIP（在线程池中运行 CPU 密集操作）
            zip_bytes = await asyncio.to_thread(
                export_utils.build_export_zip, fmt, items, class_names, split_include
            )

            # 上传到 MinIO
            now = datetime.now(timezone.utc)
            zip_obj = f"{now.year}/{now.month:02d}/{version_id}_{version_name}_{fmt}.zip"
            await storage.upload_bytes(
                storage.BUCKET_DATASETS, zip_obj, zip_bytes, "application/zip"
            )
            export_path = f"{storage.BUCKET_DATASETS}/{zip_obj}"

            # 统计 split 分布
            split_dist: dict[str, int] = {}
            for item in items:
                sp = item["split"]
                split_dist[sp] = split_dist.get(sp, 0) + 1

            # 更新 dataset_versions 表
            ver_result = await db.execute(
                select(DatasetVersion).where(DatasetVersion.id == version_id)
            )
            version = ver_result.scalar_one_or_none()
            if version:
                version.export_status = "completed"
                version.export_path = export_path
                version.sample_count = len(items)
                version.split_distribution = split_dist
                await db.commit()

            update_task(task_id,
                        status="completed",
                        export_path=export_path,
                        sample_count=len(items))

        except Exception as e:
            logger.error(f"导出任务 {task_id} 失败: {e}")
            update_task(task_id, status="failed", error=str(e))
            # 更新 DB 状态
            ver_result = await db.execute(
                select(DatasetVersion).where(DatasetVersion.id == version_id)
            )
            version = ver_result.scalar_one_or_none()
            if version:
                version.export_status = "failed"
                await db.commit()


@router.post("/api/datasets/{dataset_id}/export")
async def export_dataset(
    dataset_id: str,
    req: ExportRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    ds_result = await db.execute(select(Dataset).where(Dataset.id == dataset_id))
    ds = ds_result.scalar_one_or_none()
    if ds is None:
        return err(4040, "数据集不存在")

    if req.format not in ("yolo", "coco"):
        return err(4001, f"不支持的导出格式: {req.format}")

    task = create_task()

    # 写 dataset_versions 记录
    version = DatasetVersion(
        dataset_id=dataset_id,
        version=req.version_name,
        export_format=req.format,
        export_status="exporting",
    )
    db.add(version)
    await db.flush()
    version_id = str(version.id)
    await db.commit()

    # 任务 ID 复用 version_id 以便关联查询
    task.task_id = version_id
    from task_store import _tasks
    _tasks[version_id] = task

    background_tasks.add_task(
        _run_export, task.task_id, dataset_id, version_id,
        req.format, req.split_include, req.version_name,
    )

    return ok({"version_id": version_id, "status": "exporting"})


@router.get("/api/datasets/export/{version_id}")
async def get_export_status(version_id: str, db: AsyncSession = Depends(get_db)):
    task = get_task(version_id)

    # 兜底：内存任务丢失时从 DB 查
    if task is None:
        ver_result = await db.execute(
            select(DatasetVersion).where(DatasetVersion.id == version_id)
        )
        version = ver_result.scalar_one_or_none()
        if version is None:
            return err(4040, "导出版本不存在")
        download_url = None
        if version.export_path and version.export_status == "completed":
            bucket, obj = storage.split_path(version.export_path)
            download_url = await storage.get_presigned_url(bucket, obj)
        return ok({
            "status": version.export_status,
            "download_url": download_url,
            "sample_count": version.sample_count,
        })

    download_url = None
    if task.status == "completed" and task.export_path:
        bucket, obj = storage.split_path(task.export_path)
        download_url = await storage.get_presigned_url(bucket, obj)

    return ok({
        "status": task.status,
        "download_url": download_url,
        "sample_count": task.sample_count,
        "error": task.error,
    })
