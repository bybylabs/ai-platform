"""FFmpeg/ffprobe 工具函数，使用 asyncio.create_subprocess_exec 异步执行。"""
import asyncio
import json


async def probe_video(file_path: str) -> dict:
    """使用 ffprobe 获取视频元信息，失败返回空 dict。"""
    proc = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_streams", "-show_format",
        file_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode != 0:
        return {}
    try:
        return json.loads(stdout)
    except Exception:
        return {}


def is_h264_mp4(probe_info: dict) -> bool:
    """判断是否为标准 H.264 mp4，不满足则需要转码。"""
    if not probe_info:
        return False
    streams = probe_info.get("streams", [])
    fmt = probe_info.get("format", {}).get("format_name", "")
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        return False
    return video_stream.get("codec_name") == "h264" and "mp4" in fmt


def get_video_dimensions(probe_info: dict) -> tuple[int | None, int | None, int | None]:
    """返回 (width, height, duration_ms)，读取失败则返回 None。"""
    if not probe_info:
        return None, None, None
    streams = probe_info.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        return None, None, None
    width = video_stream.get("width")
    height = video_stream.get("height")
    duration_str = probe_info.get("format", {}).get("duration")
    duration_ms = int(float(duration_str) * 1000) if duration_str else None
    return width, height, duration_ms


async def transcode_to_h264(input_path: str, output_path: str) -> bool:
    """将视频转码为 H.264 mp4，返回是否成功。"""
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-i", input_path,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac",
        "-y", output_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    await proc.communicate()
    return proc.returncode == 0
