"""
模型轻量化路由。
POST /api/training/compress
GET  /api/training/compress/{task_id}
"""
import asyncio
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import compressor
import storage
from database import get_db, AsyncSessionLocal
from models import ModelArtifact
from response import ok, err

logger = logging.getLogger(__name__)
router = APIRouter()

# 内存任务状态（task_id → dict）
_compress_tasks: dict[str, dict] = {}


class CompressRequest(BaseModel):
    model_artifact_id: str
    method: str                         # quantization | pruning | distillation
    quantization_type: str | None = None  # fp16 | int8
    pruning_ratio: float = 0.3
    calibration_dataset_version_id: str | None = None


async def _run_compress(task_id: str, artifact_id: str, req: CompressRequest):
    async with AsyncSessionLocal() as db:
        try:
            art_result = await db.execute(
                select(ModelArtifact).where(ModelArtifact.id == artifact_id)
            )
            original = art_result.scalar_one_or_none()
            if not original:
                _compress_tasks[task_id]["status"] = "failed"
                return

            tmp_dir = Path(tempfile.mkdtemp(prefix=f"compress_{task_id[:8]}_"))
            src_path = tmp_dir / "source.pt"
            onnx_fp32_path = tmp_dir / "model_fp32.onnx"
            out_path = tmp_dir / "model_compressed.onnx"

            # 下载源模型
            bucket, obj = storage.split_path(original.model_path)
            await storage.download_to_file(bucket, obj, str(src_path))

            imgsz = 640

            if req.method == "quantization":
                # Step 1: 导出 ONNX FP32
                await asyncio.to_thread(compressor.export_to_onnx, src_path, onnx_fp32_path, imgsz)
                # Step 2: 量化
                if req.quantization_type == "fp16":
                    await asyncio.to_thread(compressor.quantize_fp16, onnx_fp32_path, out_path)
                    artifact_type = "onnx_fp16"
                else:
                    await asyncio.to_thread(compressor.quantize_int8, onnx_fp32_path, out_path)
                    artifact_type = "onnx_int8"

            elif req.method == "pruning":
                await asyncio.to_thread(
                    compressor.prune_model, src_path, out_path, req.pruning_ratio
                )
                artifact_type = "onnx_pruned"

            elif req.method == "distillation":
                _compress_tasks[task_id]["status"] = "failed"
                _compress_tasks[task_id]["error"] = "蒸馏功能开发中"
                return

            else:
                _compress_tasks[task_id]["status"] = "failed"
                return

            # 上传压缩后模型
            now = datetime.now(timezone.utc)
            obj_name = f"{now.year}/{now.month:02d}/{task_id}_{artifact_type}.onnx"
            await storage.upload_file(storage.BUCKET_MODELS, obj_name, str(out_path))
            compressed_path = f"{storage.BUCKET_MODELS}/{obj_name}"
            size_mb = await storage.get_object_size_mb(storage.BUCKET_MODELS, obj_name)

            # 测量推理延迟
            latency_ms = await asyncio.to_thread(compressor.benchmark_onnx, out_path, imgsz)

            # 写 model_artifacts 记录
            new_artifact = ModelArtifact(
                training_job_id=original.training_job_id,
                name=f"{original.name}_{artifact_type}",
                version=original.version,
                artifact_type=artifact_type,
                model_path=compressed_path,
                file_size_mb=size_mb,
                inference_latency_ms=latency_ms,
                parent_artifact_id=original.id,
                status="developing",
            )
            db.add(new_artifact)
            await db.flush()
            new_id = str(new_artifact.id)
            await db.commit()

            _compress_tasks[task_id].update({
                "status": "completed",
                "compressed_artifact_id": new_id,
                "artifact_type": artifact_type,
                "size_mb": size_mb,
                "latency_ms": latency_ms,
                "original_size_mb": original.file_size_mb,
                "original_latency_ms": original.inference_latency_ms,
            })

            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)

        except Exception as e:
            logger.error(f"轻量化任务 {task_id} 失败: {e}")
            _compress_tasks[task_id]["status"] = "failed"
            _compress_tasks[task_id]["error"] = str(e)


@router.post("/api/training/compress")
async def start_compress(
    req: CompressRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    if req.method == "distillation":
        return err(4002, "蒸馏功能开发中", status_code=501)

    art_result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == req.model_artifact_id)
    )
    if not art_result.scalar_one_or_none():
        return err(4040, "模型产物不存在")

    import uuid
    task_id = str(uuid.uuid4())
    _compress_tasks[task_id] = {"status": "running"}

    background_tasks.add_task(_run_compress, task_id, req.model_artifact_id, req)
    return ok({"task_id": task_id, "status": "running"})


@router.get("/api/training/compress/{task_id}")
async def get_compress(task_id: str):
    task = _compress_tasks.get(task_id)
    if not task:
        return err(4040, "轻量化任务不存在")

    if task["status"] != "completed":
        return ok({"status": task["status"], "error": task.get("error")})

    return ok({
        "status": "completed",
        "original": {
            "size_mb": task.get("original_size_mb"),
            "latency_ms": task.get("original_latency_ms"),
        },
        "compressed": {
            "artifact_id": task.get("compressed_artifact_id"),
            "artifact_type": task.get("artifact_type"),
            "size_mb": task.get("size_mb"),
            "latency_ms": task.get("latency_ms"),
        },
    })
