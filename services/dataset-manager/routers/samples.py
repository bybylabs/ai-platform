"""
数据集样本管理路由。
POST /api/datasets/{dataset_id}/samples        添加样本
POST /api/datasets/{dataset_id}/samples/filter 过滤查询
POST /api/datasets/{dataset_id}/create-subset  构建子数据集
"""
import asyncio
import logging
import uuid as uuid_mod

from fastapi import APIRouter, Depends, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

import fiftyone_utils
import storage
from database import get_db, AsyncSessionLocal
from models import (
    Dataset, DatasetSample, Sample, AugmentedSample,
    Annotation, SampleTag,
)
from response import ok, err

logger = logging.getLogger(__name__)
router = APIRouter()


# ── 请求模型 ──────────────────────────────────────────────────────────────

class AddSamplesRequest(BaseModel):
    sample_ids: list[str] = []
    augmented_sample_ids: list[str] = []
    split: str = "train"


class FilterRequest(BaseModel):
    tags: list[str] = []
    annotation_status: str | None = None   # "annotated" | "unannotated"
    split: str | None = None
    include_augmented: bool = True
    page: int = 1
    page_size: int = 50


class SubsetFilter(BaseModel):
    tags: list[str] = []
    annotation_status: str | None = None
    split: str | None = None


class CreateSubsetRequest(BaseModel):
    name: str
    filter: SubsetFilter
    target_split: str = "train"


# ── 辅助：构建 FiftyOne 同步数据 ──────────────────────────────────────────

async def _build_fo_sample_data(sample: Sample, annotation: Annotation | None, tags: list[str]) -> dict:
    """将 PostgreSQL 样本数据转换为 FiftyOne 样本字典。"""
    if sample.modality == "radar":
        path = sample.processed_path or sample.raw_path
    else:
        path = sample.raw_path
    filepath = storage.public_url(path)
    return {
        "filepath": filepath,
        "width": sample.width,
        "height": sample.height,
        "annotation_content": annotation.content if annotation else None,
        "tags": tags,
    }


# ── 路由：添加样本 ─────────────────────────────────────────────────────────

@router.post("/api/datasets/{dataset_id}/samples")
async def add_samples(
    dataset_id: str,
    req: AddSamplesRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    ds_result = await db.execute(select(Dataset).where(Dataset.id == dataset_id))
    ds = ds_result.scalar_one_or_none()
    if ds is None:
        return err(4040, "数据集不存在")

    added = 0
    rejected_gan = 0
    fo_samples_data = []

    # 处理原始样本
    for sid in req.sample_ids:
        # 检查是否已在数据集中
        exist = await db.execute(
            select(DatasetSample).where(
                DatasetSample.dataset_id == ds.id,
                DatasetSample.sample_id == sid,
            )
        )
        if exist.scalar_one_or_none():
            continue

        s_result = await db.execute(select(Sample).where(Sample.id == sid))
        sample = s_result.scalar_one_or_none()
        if not sample:
            continue

        ds_row = DatasetSample(dataset_id=ds.id, sample_id=sample.id, split=req.split)
        db.add(ds_row)
        added += 1

        ann_result = await db.execute(
            select(Annotation).where(Annotation.sample_id == sample.id)
            .order_by(Annotation.created_at.desc()).limit(1)
        )
        annotation = ann_result.scalar_one_or_none()

        tag_result = await db.execute(select(SampleTag).where(SampleTag.sample_id == sample.id))
        tags = [t.tag for t in tag_result.scalars().all()] + [req.split]

        fo_samples_data.append(await _build_fo_sample_data(sample, annotation, tags))

    # 处理增强样本
    for aug_id in req.augmented_sample_ids:
        exist = await db.execute(
            select(DatasetSample).where(
                DatasetSample.dataset_id == ds.id,
                DatasetSample.augmented_sample_id == aug_id,
            )
        )
        if exist.scalar_one_or_none():
            continue

        aug_result = await db.execute(select(AugmentedSample).where(AugmentedSample.id == aug_id))
        aug = aug_result.scalar_one_or_none()
        if not aug:
            continue

        # GAN 生成样本（status=uploaded）拒绝加入数据集
        if aug.status == "uploaded":
            rejected_gan += 1
            continue

        ds_row = DatasetSample(
            dataset_id=ds.id,
            augmented_sample_id=aug.id,
            split=req.split,
        )
        db.add(ds_row)
        added += 1

        # 获取增强样本的标注：优先用 annotation_transform.transformed_content，否则查 annotations 表
        ann_content = None
        if aug.annotation_id:
            if aug.annotation_transform and "transformed_content" in aug.annotation_transform:
                ann_content = aug.annotation_transform["transformed_content"]
            else:
                ann_res = await db.execute(select(Annotation).where(Annotation.id == aug.annotation_id))
                ann = ann_res.scalar_one_or_none()
                ann_content = ann.content if ann else None

        # 取源样本标签
        tag_result = await db.execute(
            select(SampleTag).where(SampleTag.sample_id == aug.source_sample_id)
        )
        tags = [t.tag for t in tag_result.scalars().all()] + [req.split, "augmented"]

        fo_samples_data.append({
            "filepath": storage.public_url(aug.augmented_path),
            "width": None,
            "height": None,
            "annotation_content": ann_content,
            "tags": tags,
        })

    await db.commit()

    # 异步同步到 FiftyOne
    if fo_samples_data and ds.fiftyone_dataset_name:
        fo_name = ds.fiftyone_dataset_name
        background_tasks.add_task(
            asyncio.to_thread,
            fiftyone_utils.add_samples_to_fo_dataset,
            fo_name, fo_samples_data,
        )

    return ok({
        "added_count": added,
        "rejected_gan_count": rejected_gan,
        "message": "GAN 生成样本（status=uploaded）需先完成标注才能加入数据集" if rejected_gan else "success",
    })


# ── 路由：过滤查询 ─────────────────────────────────────────────────────────

@router.post("/api/datasets/{dataset_id}/samples/filter")
async def filter_samples(
    dataset_id: str,
    req: FilterRequest,
    db: AsyncSession = Depends(get_db),
):
    ds_result = await db.execute(select(Dataset).where(Dataset.id == dataset_id))
    ds = ds_result.scalar_one_or_none()
    if ds is None:
        return err(4040, "数据集不存在")

    # 查 dataset_samples
    query = select(DatasetSample).where(DatasetSample.dataset_id == ds.id)
    if req.split:
        query = query.where(DatasetSample.split == req.split)
    if not req.include_augmented:
        query = query.where(DatasetSample.augmented_sample_id.is_(None))

    ds_rows_result = await db.execute(query)
    all_rows = ds_rows_result.scalars().all()

    # 过滤：标签 + 标注状态（在 Python 层过滤，demo 规模够用）
    filtered = []
    for row in all_rows:
        if row.sample_id:
            s_res = await db.execute(select(Sample).where(Sample.id == row.sample_id))
            sample = s_res.scalar_one_or_none()
            if not sample:
                continue

            # 标签过滤
            if req.tags:
                tag_res = await db.execute(select(SampleTag).where(SampleTag.sample_id == sample.id))
                sample_tags = {t.tag for t in tag_res.scalars().all()}
                if not all(t in sample_tags for t in req.tags):
                    continue

            # 标注状态过滤
            ann_res = await db.execute(
                select(Annotation).where(Annotation.sample_id == sample.id).limit(1)
            )
            annotation = ann_res.scalar_one_or_none()
            if req.annotation_status == "annotated" and not annotation:
                continue
            if req.annotation_status == "unannotated" and annotation:
                continue

            filtered.append({"row": row, "sample": sample, "annotation": annotation})

        elif row.augmented_sample_id:
            aug_res = await db.execute(select(AugmentedSample).where(AugmentedSample.id == row.augmented_sample_id))
            aug = aug_res.scalar_one_or_none()
            if not aug:
                continue
            filtered.append({"row": row, "aug": aug, "annotation": None})

    total = len(filtered)
    offset = (req.page - 1) * req.page_size
    page_items = filtered[offset: offset + req.page_size]

    items = []
    for entry in page_items:
        row = entry["row"]
        if "sample" in entry:
            sample = entry["sample"]
            annotation = entry["annotation"]
            thumbnail_url = None
            if sample.modality == "image":
                bucket, obj = storage.split_path(sample.raw_path)
                thumbnail_url = f"{storage.settings.gateway_public_url}/api/files/thumbnail?path={sample.raw_path}"
            items.append({
                "id": str(sample.id),
                "type": "original",
                "name": sample.name,
                "modality": sample.modality,
                "split": row.split,
                "status": sample.status,
                "thumbnail_url": thumbnail_url,
                "annotation_summary": annotation.labels_summary if annotation else None,
            })
        else:
            aug = entry["aug"]
            items.append({
                "id": str(aug.id),
                "type": "augmented",
                "name": aug.augmented_path.split("/")[-1],
                "modality": "augmented",
                "split": row.split,
                "status": aug.status,
                "thumbnail_url": None,
                "annotation_summary": None,
            })

    return ok({"total": total, "page": req.page, "page_size": req.page_size, "items": items})


# ── 路由：构建子数据集 ─────────────────────────────────────────────────────

@router.post("/api/datasets/{dataset_id}/create-subset")
async def create_subset(
    dataset_id: str,
    req: CreateSubsetRequest,
    db: AsyncSession = Depends(get_db),
):
    ds_result = await db.execute(select(Dataset).where(Dataset.id == dataset_id))
    ds = ds_result.scalar_one_or_none()
    if ds is None:
        return err(4040, "源数据集不存在")

    # 检查目标数据集名称
    exist = await db.execute(select(Dataset).where(Dataset.name == req.name))
    if exist.scalar_one_or_none():
        return err(4091, f"数据集名称 '{req.name}' 已存在")

    # 用 filter 路由的逻辑复用：内部调用
    filter_req = FilterRequest(
        tags=req.filter.tags,
        annotation_status=req.filter.annotation_status,
        split=req.filter.split,
        page=1,
        page_size=100000,
    )
    # 直接在 DB 查询（不走 HTTP）
    query = select(DatasetSample).where(DatasetSample.dataset_id == ds.id)
    if req.filter.split:
        query = query.where(DatasetSample.split == req.filter.split)
    ds_rows_result = await db.execute(query)
    all_rows = ds_rows_result.scalars().all()

    # 过滤
    matching_sample_ids = []
    for row in all_rows:
        if not row.sample_id:
            continue
        if req.filter.tags:
            tag_res = await db.execute(select(SampleTag).where(SampleTag.sample_id == row.sample_id))
            sample_tags = {t.tag for t in tag_res.scalars().all()}
            if not all(t in sample_tags for t in req.filter.tags):
                continue
        if req.filter.annotation_status == "annotated":
            ann_res = await db.execute(
                select(Annotation).where(Annotation.sample_id == row.sample_id).limit(1)
            )
            if not ann_res.scalar_one_or_none():
                continue
        matching_sample_ids.append(str(row.sample_id))

    if not matching_sample_ids:
        return err(4001, "过滤条件未匹配到任何样本")

    # 创建新数据集
    new_ds = Dataset(
        name=req.name,
        description=f"子数据集，来源：{ds.name}",
        modality=ds.modality,
        task_type=ds.task_type,
    )
    db.add(new_ds)
    await db.flush()

    fo_name = await asyncio.to_thread(
        fiftyone_utils.create_fo_dataset, str(new_ds.id), req.name
    )
    new_ds.fiftyone_dataset_name = fo_name

    for sid in matching_sample_ids:
        db.add(DatasetSample(dataset_id=new_ds.id, sample_id=sid, split=req.target_split))

    await db.commit()

    return ok({"dataset_id": str(new_ds.id), "sample_count": len(matching_sample_ids)})
