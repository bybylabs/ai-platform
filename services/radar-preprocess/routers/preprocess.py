"""
雷达预处理接口：
  POST /api/radar/preprocess   — 触发异步处理，立即返回 task_id
  GET  /api/radar/preprocess/{task_id} — 查询任务状态和结果
"""
import asyncio
import logging
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

import storage
from config import settings
from database import AsyncSessionLocal, get_db
from models import Sample
from processors import loader, spectrogram, range_doppler
from response import err, ok
from task_store import task_store

logger = logging.getLogger(__name__)
router = APIRouter()

SUPPORTED_TYPES = {"spectrogram", "range_doppler"}


# ── 请求体 ────────────────────────────────────────────────────────────────

class PreprocessBody(BaseModel):
    sample_id: str
    process_types: list[str]
    params: Optional[dict] = None   # {process_type: {param: value}}


# ── 后台任务 ──────────────────────────────────────────────────────────────

async def _run_preprocess(task_id: str, sample_id_str: str, raw_path: str,
                          process_types: list[str], params: dict) -> None:
    """下载雷达原始文件 → 加载 numpy 数组 → 各处理器 → 上传 PNG → 更新 DB。"""
    tmp_path = None
    try:
        # 1. 从 MinIO 下载原始文件
        parts = raw_path.split("/", 1)
        file_bytes = await storage.get_object_bytes(parts[0], parts[1])

        suffix = "." + parts[1].rsplit(".", 1)[-1] if "." in parts[1] else ".npy"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        # 2. 加载信号（CPU 密集，放线程池）
        signal = await asyncio.to_thread(loader.load_signal, tmp_path)

        # 3. 执行各处理类型
        year = datetime.now(timezone.utc).strftime("%Y")
        month = datetime.now(timezone.utc).strftime("%m")
        results = []

        for proc_type in process_types:
            p = (params or {}).get(proc_type, {})

            if proc_type == "spectrogram":
                png = await asyncio.to_thread(
                    spectrogram.generate,
                    signal,
                    p.get("window_size", 256),
                    p.get("overlap", 0.5),
                    p.get("colormap", "viridis"),
                )
                obj = f"{year}/{month}/{sample_id_str}_spectrogram.png"

            elif proc_type == "range_doppler":
                png = await asyncio.to_thread(
                    range_doppler.generate,
                    signal,
                    p.get("range_bins", 256),
                    p.get("doppler_bins", 128),
                )
                obj = f"{year}/{month}/{sample_id_str}_range_doppler.png"
            else:
                continue

            await storage.upload_bytes(storage.BUCKET_PROCESSED, obj, png, "image/png")
            output_path = f"processed-data/{obj}"
            results.append({
                "process_type": proc_type,
                "output_path": output_path,
                "preview_url": f"{settings.gateway_public_url}/api/files/download?path={output_path}",
            })

        # 4. 更新 samples 表：processed_path = spectrogram 优先，status = ready
        primary = next((r for r in results if r["process_type"] == "spectrogram"), None)
        if not primary and results:
            primary = results[0]

        async with AsyncSessionLocal() as session:
            sample = await session.get(Sample, uuid.UUID(sample_id_str))
            if sample and primary:
                sample.processed_path = primary["output_path"]
                sample.status = "ready"
                sample.updated_at = datetime.now(timezone.utc)
                await session.commit()

        task_store.update(task_id, status="completed", results=results)
        logger.info("雷达预处理完成 task_id=%s results=%d 条", task_id, len(results))

    except Exception as exc:
        logger.error("雷达预处理失败 task_id=%s: %s", task_id, exc, exc_info=True)
        task_store.update(task_id, status="failed", error=str(exc))
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)


# ── 路由 ─────────────────────────────────────────────────────────────────

@router.post("/api/radar/preprocess")
async def start_preprocess(
    body: PreprocessBody,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    # 校验 process_types
    invalid = [t for t in body.process_types if t not in SUPPORTED_TYPES]
    if invalid:
        return err(4001, f"不支持的处理类型: {invalid}，支持: {sorted(SUPPORTED_TYPES)}")

    # 校验样本
    try:
        sid = uuid.UUID(body.sample_id)
    except ValueError:
        return err(4002, "sample_id 格式无效")

    sample = await db.get(Sample, sid)
    if not sample:
        return err(4404, "样本不存在", status_code=404)
    if sample.modality != "radar":
        return err(4003, "只支持 radar 模态的预处理")
    if not sample.raw_path:
        return err(4004, "样本尚未上传原始文件")

    task_id = str(uuid.uuid4())
    task_store.create(task_id, body.sample_id, body.process_types)

    background_tasks.add_task(
        _run_preprocess,
        task_id, body.sample_id, sample.raw_path,
        body.process_types, body.params or {},
    )

    return ok({"task_id": task_id, "status": "processing"})


@router.get("/api/radar/preprocess/{task_id}")
async def get_preprocess_status(task_id: str):
    task = task_store.get(task_id)
    if not task:
        return err(4404, "任务不存在（服务重启后任务记录会丢失）", status_code=404)
    return ok(task)
