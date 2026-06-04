"""
图像自动标注：YOLOv8n + SAHI 切片推理。
权重文件：weights/yolov8n.pt（不存在时 ultralytics 自动从官方下载）。
MinIO 公开 URL 在容器内替换为内部地址后再下载。
"""
import asyncio
import logging
from pathlib import Path

from config import settings

logger = logging.getLogger(__name__)

WEIGHTS_PATH = Path("weights/yolov8n.pt")
MODEL_VERSION = "yolov8n-sahi-v1"

_model = None   # AutoDetectionModel，启动时加载


def _internal_url(url: str) -> str:
    """将公开 MinIO URL 替换为容器内可达的内部地址。"""
    return url.replace(settings.minio_public_url, f"http://{settings.minio_endpoint}")


def load() -> None:
    """启动时调用，加载 SAHI + YOLOv8n 模型（阻塞，在线程池中运行）。"""
    global _model
    from sahi import AutoDetectionModel

    weights = str(WEIGHTS_PATH) if WEIGHTS_PATH.exists() else "yolov8n.pt"
    logger.info("加载图像标注模型: %s", weights)
    _model = AutoDetectionModel.from_pretrained(
        model_type="ultralytics",
        model_path=weights,
        confidence_threshold=0.3,
        device="cpu",
    )
    logger.info("图像标注模型加载完成")


def is_loaded() -> bool:
    return _model is not None


def _predict_sync(image_url: str, confidence_threshold: float) -> list[dict]:
    """同步推理，在线程池中调用。"""
    from sahi.predict import get_sliced_prediction

    internal = _internal_url(image_url)
    result = get_sliced_prediction(
        internal,
        _model,
        slice_height=512,
        slice_width=512,
        overlap_height_ratio=0.2,
        overlap_width_ratio=0.2,
        perform_standard_pred=True,
        postprocess_type="GREEDYNMM",
        postprocess_match_metric="IOS",
        postprocess_match_threshold=0.5,
        verbose=0,
    )

    items = []
    for pred in result.object_prediction_list:
        if pred.score.value < confidence_threshold:
            continue
        bbox = pred.bbox
        img_w = result.image_width
        img_h = result.image_height
        items.append({
            "id": f"bbox_{len(items):04d}",
            "type": "rectanglelabels",
            "from_name": "bbox",
            "to_name": "image",
            "original_width": img_w,
            "original_height": img_h,
            "value": {
                "x": (bbox.minx / img_w) * 100,
                "y": (bbox.miny / img_h) * 100,
                "width": ((bbox.maxx - bbox.minx) / img_w) * 100,
                "height": ((bbox.maxy - bbox.miny) / img_h) * 100,
                "rotation": 0,
                "rectanglelabels": [pred.category.name],
            },
            "score": pred.score.value,
        })

    score = max((p.score.value for p in result.object_prediction_list), default=0.0)
    return items, score


async def predict(image_url: str, confidence_threshold: float = 0.5) -> dict:
    items, score = await asyncio.to_thread(_predict_sync, image_url, confidence_threshold)
    return {"result": items, "score": score, "model_version": MODEL_VERSION}
