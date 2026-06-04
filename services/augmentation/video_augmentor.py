"""
视频增强核心逻辑。
逐帧处理，使用 A.ReplayCompose 保证同一视频所有帧使用相同随机参数。
输出用 ffmpeg 重编码为 H.264 mp4，确保浏览器兼容。

几何变换在视频上会改变空间结构，视频帧级标注坐标（LS videorectangle sequence）
变换复杂，演示阶段有意不实现，统一 copy 标注。
"""
import asyncio
import tempfile
from pathlib import Path
import numpy as np
import cv2
import ffmpeg
from transform_utils import build_replay_compose


async def augment_video(video_bytes: bytes, pipeline_cfg: list[dict]) -> tuple[bytes, str]:
    """
    对视频应用增强流水线（逐帧，ReplayCompose 保持空间一致性）。
    Returns:
        augmented_video_bytes: H.264 mp4 字节
        annotation_handling: "copy"（视频几何变换暂不自动变换标注坐标）
    """
    return await asyncio.to_thread(_augment_video_sync, video_bytes, pipeline_cfg)


def _augment_video_sync(video_bytes: bytes, pipeline_cfg: list[dict]) -> tuple[bytes, str]:
    replay_compose = build_replay_compose(pipeline_cfg)

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp_in:
        tmp_in.write(video_bytes)
        tmp_in_path = Path(tmp_in.name)

    # OpenCV 先写 mp4v 中间文件，再用 ffmpeg 转 H.264
    tmp_raw_path = tmp_in_path.with_suffix(".raw.mp4")
    tmp_out_path = tmp_in_path.with_suffix(".out.mp4")

    try:
        cap = cv2.VideoCapture(str(tmp_in_path))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0

        ret, first_frame = cap.read()
        if not ret:
            cap.release()
            return video_bytes, "copy"

        first_rgb = cv2.cvtColor(first_frame, cv2.COLOR_BGR2RGB)
        first_result = replay_compose(image=first_rgb)
        replay_data = first_result["replay"]
        out_h, out_w = first_result["image"].shape[:2]

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(tmp_raw_path), fourcc, fps, (out_w, out_h))

        first_out_bgr = cv2.cvtColor(first_result["image"], cv2.COLOR_RGB2BGR)
        writer.write(first_out_bgr)

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frame_result = replay_compose.replay(replay_data, image=frame_rgb)
            out_bgr = cv2.cvtColor(frame_result["image"], cv2.COLOR_RGB2BGR)
            writer.write(out_bgr)

        cap.release()
        writer.release()

        # 用 ffmpeg 转码为 H.264，浏览器可直接播放
        (
            ffmpeg
            .input(str(tmp_raw_path))
            .output(str(tmp_out_path), vcodec="libx264", acodec="copy", preset="fast", crf=23)
            .overwrite_output()
            .run(quiet=True)
        )

        augmented_bytes = tmp_out_path.read_bytes()
    finally:
        tmp_in_path.unlink(missing_ok=True)
        tmp_raw_path.unlink(missing_ok=True)
        tmp_out_path.unlink(missing_ok=True)

    return augmented_bytes, "copy"
