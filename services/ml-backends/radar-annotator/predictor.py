"""
雷达图像自动标注：YOLOv8n（无 SAHI，雷达时频图/RD图分辨率较低，无需切片）。
输入为预处理后的 PNG 图像 URL，确保 RGB 3 通道。
"""
import asyncio
import logging
from io import BytesIO
from pathlib import Path

import numpy as np
from minio import Minio
from PIL import Image

from config import settings

logger = logging.getLogger(__name__)

WEIGHTS_PATH = Path("weights/yolov8n.pt")
MODEL_VERSION = "yolov8n-radar-v1"

_minio = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_root_user,
    secret_key=settings.minio_root_password,
    secure=False,
)


def _internal_url(url: str) -> str:
    return url.replace(settings.minio_public_url, f"http://{settings.minio_endpoint}")


def _download_image(url: str) -> np.ndarray:
    """从 MinIO 下载图像，返回 RGB numpy 数组（确保 3 通道）。"""
    path = _internal_url(url).replace(f"http://{settings.minio_endpoint}/", "", 1)
    bucket, obj = path.split("/", 1)
    response = _minio.get_object(bucket, obj)
    try:
        data = response.read()
    finally:
        response.close()
        response.release_conn()

    img = Image.open(BytesIO(data)).convert("RGB")
    return np.array(img)


def _predict_sync(image_url: str, confidence_threshold: float) -> dict:
    from ultralytics import YOLO

    weights = str(WEIGHTS_PATH) if WEIGHTS_PATH.exists() else "yolov8n.pt"
    model = YOLO(weights)

    img_arr = _download_image(image_url)
    img_h, img_w = img_arr.shape[:2]

    results = model(img_arr, conf=confidence_threshold, verbose=False)[0]

    items = []
    for box in results.boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        conf = float(box.conf[0])
        cls_id = int(box.cls[0])
        label = model.names.get(cls_id, "object")

        items.append({
            "id": f"bbox_{len(items):04d}",
            "type": "rectanglelabels",
            "from_name": "bbox",
            "to_name": "image",
            "original_width": img_w,
            "original_height": img_h,
            "value": {
                "x": round((x1 / img_w) * 100, 2),
                "y": round((y1 / img_h) * 100, 2),
                "width": round(((x2 - x1) / img_w) * 100, 2),
                "height": round(((y2 - y1) / img_h) * 100, 2),
                "rotation": 0,
                "rectanglelabels": [label],
            },
            "score": conf,
        })

    score = max((float(b.conf[0]) for b in results.boxes), default=0.0)
    return {"result": items, "score": score, "model_version": MODEL_VERSION}


async def predict(image_url: str, confidence_threshold: float = 0.5) -> dict:
    return await asyncio.to_thread(_predict_sync, image_url, confidence_threshold)
