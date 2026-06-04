"""
视频自动标注：YOLOv8n 逐帧检测 + ByteTrack 多目标跟踪。
关键帧策略：每 KEYFRAME_INTERVAL 帧取一个关键帧，LS 在关键帧间自动插值补帧。
"""
import asyncio
import logging
import tempfile
from pathlib import Path

import cv2
import numpy as np
from minio import Minio

from config import settings

logger = logging.getLogger(__name__)

WEIGHTS_PATH = Path("weights/yolov8n.pt")
MODEL_VERSION = "yolov8n-bytetrack-v1"
KEYFRAME_INTERVAL = 5

_minio = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_root_user,
    secret_key=settings.minio_root_password,
    secure=False,
)


def _internal_url(url: str) -> str:
    return url.replace(settings.minio_public_url, f"http://{settings.minio_endpoint}")


def _parse_minio_path(url: str) -> tuple[str, str]:
    """'http://minio:9000/raw-data/2026/06/abc.mp4' → ('raw-data', '2026/06/abc.mp4')"""
    path = url.replace(f"http://{settings.minio_endpoint}/", "", 1)
    bucket, obj = path.split("/", 1)
    return bucket, obj


def _download_video(url: str) -> str:
    """从 MinIO 下载视频到临时文件，返回临时文件路径。"""
    bucket, obj = _parse_minio_path(_internal_url(url))
    suffix = "." + obj.rsplit(".", 1)[-1] if "." in obj else ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp_path = tmp.name
    response = _minio.get_object(bucket, obj)
    try:
        with open(tmp_path, "wb") as f:
            f.write(response.read())
    finally:
        response.close()
        response.release_conn()
    return tmp_path


def _predict_video_sync(
    video_url: str,
    confidence_threshold: float,
    keyframe_interval: int,
) -> dict:
    from ultralytics import YOLO
    from boxmot import ByteTrack

    weights = str(WEIGHTS_PATH) if WEIGHTS_PATH.exists() else "yolov8n.pt"
    model = YOLO(weights)
    tracker = ByteTrack()

    tmp_path = _download_video(video_url)
    try:
        cap = cv2.VideoCapture(tmp_path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps

        all_tracks: dict[int, list] = {}  # track_id → keyframe list
        frame_idx = 0

        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            results = model(frame, conf=confidence_threshold, verbose=False)[0]
            dets = results.boxes.data.cpu().numpy() if len(results.boxes) > 0 else np.empty((0, 6))
            tracks = tracker.update(dets, frame)

            if frame_idx % keyframe_interval == 0 and len(tracks) > 0:
                for track in tracks:
                    x1, y1, x2, y2 = int(track[0]), int(track[1]), int(track[2]), int(track[3])
                    track_id = int(track[4])
                    cls_id = int(track[6]) if track.shape[0] > 6 else 0
                    label = model.names.get(cls_id, "object")

                    if track_id not in all_tracks:
                        all_tracks[track_id] = {"label": label, "keyframes": []}
                    all_tracks[track_id]["keyframes"].append({
                        "frame": frame_idx,
                        "time": round(frame_idx / fps, 3),
                        "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                        "w": frame.shape[1], "h": frame.shape[0],
                    })
            frame_idx += 1

        cap.release()
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    # 转换为 LS videorectangle format
    result_items = []
    for track_id, info in all_tracks.items():
        keyframes = info["keyframes"]
        if not keyframes:
            continue
        sequence = []
        for kf in keyframes:
            w, h = kf["w"], kf["h"]
            sequence.append({
                "frame": kf["frame"],
                "time": kf["time"],
                "x": round((kf["x1"] / w) * 100, 2),
                "y": round((kf["y1"] / h) * 100, 2),
                "width": round(((kf["x2"] - kf["x1"]) / w) * 100, 2),
                "height": round(((kf["y2"] - kf["y1"]) / h) * 100, 2),
                "rotation": 0,
                "enabled": True,
            })
        result_items.append({
            "id": f"track_{track_id:04d}",
            "type": "videorectangle",
            "from_name": "bbox",
            "to_name": "video",
            "value": {
                "framesCount": total_frames,
                "duration": round(duration, 3),
                "sequence": sequence,
                "labels": [info["label"]],
            },
            "score": 0.8,
        })

    return {"result": result_items, "score": 0.8, "model_version": MODEL_VERSION}


async def predict(video_url: str, confidence_threshold: float = 0.5) -> dict:
    return await asyncio.to_thread(
        _predict_video_sync, video_url, confidence_threshold, KEYFRAME_INTERVAL
    )
