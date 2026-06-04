"""文件服务：从 MinIO 代理下载和缩略图生成。"""
from io import BytesIO
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image
import storage
from minio.error import S3Error

router = APIRouter(prefix="/api/files")


def _parse_path(path: str) -> tuple[str, str]:
    """'raw-data/2026/06/abc.jpg' → ('raw-data', '2026/06/abc.jpg')"""
    parts = path.split("/", 1)
    if len(parts) != 2:
        raise HTTPException(400, "路径格式无效，期望 bucket/object/name")
    return parts[0], parts[1]


@router.get("/download")
async def download(path: str):
    bucket, object_name = _parse_path(path)
    try:
        data = await storage.get_object_bytes(bucket, object_name)
    except S3Error:
        raise HTTPException(404, "文件不存在")

    filename = object_name.split("/")[-1]
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    content_type_map = {
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
        "mp4": "video/mp4", "avi": "video/x-msvideo",
        "npy": "application/octet-stream", "npz": "application/octet-stream",
        "mat": "application/octet-stream",
    }
    content_type = content_type_map.get(suffix, "application/octet-stream")
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/thumbnail")
async def thumbnail(path: str, width: int = 200):
    bucket, object_name = _parse_path(path)
    try:
        data = await storage.get_object_bytes(bucket, object_name)
    except S3Error:
        raise HTTPException(404, "文件不存在")

    try:
        img = Image.open(BytesIO(data))
        ratio = width / img.width
        height = max(1, int(img.height * ratio))
        img = img.resize((width, height), Image.LANCZOS)
        out = BytesIO()
        img.convert("RGB").save(out, format="JPEG", quality=85)
        out.seek(0)
        return Response(content=out.read(), media_type="image/jpeg")
    except Exception:
        raise HTTPException(422, "无法生成缩略图")
