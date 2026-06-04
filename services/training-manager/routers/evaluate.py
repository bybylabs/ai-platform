"""
模型测试评估路由。
POST /api/training/evaluate
GET  /api/training/evaluate/{eval_id}
"""
import asyncio
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import mlflow
from fastapi import APIRouter, Depends, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import storage
from config import settings
from database import get_db, AsyncSessionLocal
from models import ModelArtifact, DatasetVersion, EvaluationResult
from response import ok, err

logger = logging.getLogger(__name__)
router = APIRouter()


class EvaluateRequest(BaseModel):
    model_artifact_id: str
    dataset_version_id: str


async def _run_evaluate(eval_id: str, artifact_id: str, dataset_version_id: str):
    """后台评估任务：下载模型+数据集 → 推理 → 计算指标 → 写 DB + MLflow。"""
    async with AsyncSessionLocal() as db:
        try:
            art_result = await db.execute(
                select(ModelArtifact).where(ModelArtifact.id == artifact_id)
            )
            artifact = art_result.scalar_one_or_none()
            ver_result = await db.execute(
                select(DatasetVersion).where(DatasetVersion.id == dataset_version_id)
            )
            ver = ver_result.scalar_one_or_none()

            if not artifact or not ver:
                return

            tmp_dir = Path(tempfile.mkdtemp(prefix=f"eval_{eval_id[:8]}_"))
            model_local = tmp_dir / "model.pt"
            dataset_dir = tmp_dir / "dataset"

            # 下载模型和数据集
            bucket, obj = storage.split_path(artifact.model_path)
            await storage.download_to_file(bucket, obj, str(model_local))
            if ver.export_path:
                import zipfile, io
                zip_bytes = await storage.get_object_bytes(*storage.split_path(ver.export_path))
                dataset_dir.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                    zf.extractall(dataset_dir)

            # 调用 ultralytics 评估（YOLOv8）
            metrics_dict = {}
            confusion = None
            per_class = {}

            try:
                from ultralytics import YOLO
                model = YOLO(str(model_local))
                data_yaml = dataset_dir / "data.yaml"
                if data_yaml.exists():
                    results = model.val(data=str(data_yaml), split="val", verbose=False)
                    metrics_dict = {
                        "map50": round(float(results.box.map50), 4),
                        "map75": round(float(results.box.map75), 4),
                        "precision": round(float(results.box.mp), 4),
                        "recall": round(float(results.box.mr), 4),
                        "f1": round(
                            2 * float(results.box.mp) * float(results.box.mr)
                            / max(float(results.box.mp) + float(results.box.mr), 1e-6),
                            4,
                        ),
                    }
                    per_class = {
                        name: {"ap50": round(float(ap), 4)}
                        for name, ap in zip(
                            results.names.values(),
                            results.box.ap50.tolist() if hasattr(results.box, "ap50") else [],
                        )
                    }
            except Exception as e:
                logger.warning(f"ultralytics 评估失败，返回模拟指标: {e}")
                metrics_dict = {"map50": 0.0, "map75": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0}

            # 记录 MLflow
            mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
            with mlflow.start_run() as run:
                mlflow.log_metrics(metrics_dict)
                mlflow_run_id = run.info.run_id

            # 写 evaluation_results 表
            eval_row = (await db.execute(
                select(EvaluationResult).where(EvaluationResult.id == eval_id)
            )).scalar_one_or_none()
            if eval_row:
                eval_row.metrics = metrics_dict
                eval_row.per_class_metrics = per_class
                eval_row.confusion_matrix = confusion
                eval_row.mlflow_run_id = mlflow_run_id
                await db.commit()

            # 更新 model_artifacts.eval_metrics
            artifact.eval_metrics = metrics_dict
            await db.commit()

            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)

        except Exception as e:
            logger.error(f"评估任务 {eval_id} 失败: {e}")


@router.post("/api/training/evaluate")
async def start_evaluate(
    req: EvaluateRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    art_result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == req.model_artifact_id)
    )
    if not art_result.scalar_one_or_none():
        return err(4040, "模型产物不存在")

    ver_result = await db.execute(
        select(DatasetVersion).where(DatasetVersion.id == req.dataset_version_id)
    )
    if not ver_result.scalar_one_or_none():
        return err(4040, "数据集版本不存在")

    eval_row = EvaluationResult(
        model_artifact_id=req.model_artifact_id,
        dataset_version_id=req.dataset_version_id,
        metrics={},
    )
    db.add(eval_row)
    await db.flush()
    eval_id = str(eval_row.id)
    await db.commit()

    background_tasks.add_task(_run_evaluate, eval_id, req.model_artifact_id, req.dataset_version_id)
    return ok({"eval_id": eval_id, "status": "running"})


@router.get("/api/training/evaluate/{eval_id}")
async def get_evaluate(eval_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(EvaluationResult).where(EvaluationResult.id == eval_id)
    )
    row = result.scalar_one_or_none()
    if not row:
        return err(4040, "评估结果不存在")

    status = "completed" if row.metrics else "running"
    return ok({
        "status": status,
        "metrics": row.metrics or {},
        "confusion_matrix": row.confusion_matrix,
        "per_class_metrics": row.per_class_metrics or {},
        "visualization_urls": row.result_visualizations or [],
    })
