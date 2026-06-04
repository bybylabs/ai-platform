"""
数据集 CRUD 路由。
POST /api/datasets
GET  /api/datasets
GET  /api/datasets/{dataset_id}
GET  /api/datasets/{dataset_id}/browse
"""
import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

import fiftyone_utils
from database import get_db, AsyncSessionLocal
from models import Dataset, DatasetSample, Sample, AugmentedSample, Annotation, SampleTag
from response import ok, err
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


class CreateDatasetRequest(BaseModel):
    name: str
    description: str = ""
    modality: str
    task_type: str


@router.post("/api/datasets")
async def create_dataset(req: CreateDatasetRequest, db: AsyncSession = Depends(get_db)):
    # 检查名称唯一性
    existing = await db.execute(select(Dataset).where(Dataset.name == req.name))
    if existing.scalar_one_or_none():
        return err(4091, f"数据集名称 '{req.name}' 已存在")

    dataset = Dataset(
        name=req.name,
        description=req.description,
        modality=req.modality,
        task_type=req.task_type,
    )
    db.add(dataset)
    await db.flush()   # 获取 dataset.id

    # 在 FiftyOne 中创建对应数据集
    fo_name = await asyncio.to_thread(
        fiftyone_utils.create_fo_dataset, str(dataset.id), req.name
    )
    dataset.fiftyone_dataset_name = fo_name
    await db.commit()

    return ok({"dataset_id": str(dataset.id), "fiftyone_dataset_name": fo_name})


@router.get("/api/datasets")
async def list_datasets(page: int = 1, page_size: int = 20, db: AsyncSession = Depends(get_db)):
    offset = (page - 1) * page_size

    total_result = await db.execute(select(func.count()).select_from(Dataset))
    total = total_result.scalar()

    result = await db.execute(
        select(Dataset).order_by(Dataset.created_at.desc()).offset(offset).limit(page_size)
    )
    datasets = result.scalars().all()

    items = []
    for ds in datasets:
        count_result = await db.execute(
            select(func.count()).select_from(DatasetSample)
            .where(DatasetSample.dataset_id == ds.id)
        )
        sample_count = count_result.scalar() or 0
        items.append({
            "id": str(ds.id),
            "name": ds.name,
            "description": ds.description,
            "modality": ds.modality,
            "task_type": ds.task_type,
            "sample_count": sample_count,
            "created_at": ds.created_at.isoformat() if ds.created_at else None,
        })

    return ok({"total": total, "page": page, "page_size": page_size, "items": items})


@router.get("/api/datasets/{dataset_id}")
async def get_dataset(dataset_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Dataset).where(Dataset.id == dataset_id))
    ds = result.scalar_one_or_none()
    if ds is None:
        return err(4040, "数据集不存在")

    # 样本统计
    ds_rows_result = await db.execute(
        select(DatasetSample).where(DatasetSample.dataset_id == ds.id)
    )
    ds_rows = ds_rows_result.scalars().all()

    total = len(ds_rows)
    split_dist: dict[str, int] = {}
    original_count = 0
    augmented_count = 0
    annotated_count = 0
    class_dist: dict[str, int] = {}
    tag_dist: dict[str, int] = {}

    for row in ds_rows:
        sp = row.split or "train"
        split_dist[sp] = split_dist.get(sp, 0) + 1

        if row.augmented_sample_id:
            augmented_count += 1
        else:
            original_count += 1

        # 获取对应的样本 ID 查标注和标签
        sample_id = row.sample_id
        if sample_id:
            ann_result = await db.execute(
                select(Annotation)
                .where(Annotation.sample_id == sample_id)
                .limit(1)
            )
            ann = ann_result.scalar_one_or_none()
            if ann:
                annotated_count += 1
                if ann.labels_summary:
                    for label, cnt in ann.labels_summary.items():
                        class_dist[label] = class_dist.get(label, 0) + cnt

            tag_result = await db.execute(
                select(SampleTag).where(SampleTag.sample_id == sample_id)
            )
            for tag_row in tag_result.scalars().all():
                tag_dist[tag_row.tag] = tag_dist.get(tag_row.tag, 0) + 1

    annotated_ratio = round(annotated_count / total, 4) if total > 0 else 0.0

    return ok({
        "id": str(ds.id),
        "name": ds.name,
        "description": ds.description,
        "modality": ds.modality,
        "task_type": ds.task_type,
        "fiftyone_dataset_name": ds.fiftyone_dataset_name,
        "created_at": ds.created_at.isoformat() if ds.created_at else None,
        "stats": {
            "total_samples": total,
            "split": split_dist,
            "annotated_ratio": annotated_ratio,
            "class_distribution": class_dist,
            "augmented_count": augmented_count,
            "original_count": original_count,
            "tag_distribution": tag_dist,
        },
    })


@router.get("/api/datasets/{dataset_id}/browse")
async def browse_dataset(dataset_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Dataset).where(Dataset.id == dataset_id))
    ds = result.scalar_one_or_none()
    if ds is None:
        return err(4040, "数据集不存在")
    # FiftyOne App 直接暴露 :5151，前端 iframe 加载
    return ok({"browse_url": "http://localhost:5151"})
