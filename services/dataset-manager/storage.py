"""MinIO 操作封装。"""
import asyncio
from io import BytesIO
from datetime import timedelta
from minio import Minio
from minio.error import S3Error
from config import settings

_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_root_user,
    secret_key=settings.minio_root_password,
    secure=False,
)

BUCKET_RAW = "raw-data"
BUCKET_PROCESSED = "processed-data"
BUCKET_AUGMENTED = "augmented-data"
BUCKET_DATASETS = "datasets"


async def upload_bytes(bucket: str, object_name: str, data: bytes, content_type: str = "application/octet-stream") -> None:
    await asyncio.to_thread(
        _client.put_object,
        bucket, object_name, BytesIO(data), len(data),
        content_type=content_type,
    )


async def get_object_bytes(bucket: str, object_name: str) -> bytes:
    def _read():
        response = _client.get_object(bucket, object_name)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()
    return await asyncio.to_thread(_read)


async def get_presigned_url(bucket: str, object_name: str, expires_hours: int = 72) -> str:
    url = await asyncio.to_thread(
        _client.presigned_get_object,
        bucket, object_name,
        expires=timedelta(hours=expires_hours),
    )
    return url.replace(f"http://{settings.minio_endpoint}", settings.minio_public_url)


def split_path(full_path: str) -> tuple[str, str]:
    """将 'bucket/year/month/file.jpg' 拆分为 (bucket, 'year/month/file.jpg')。"""
    parts = full_path.split("/", 1)
    return parts[0], parts[1]


async def download_from_path(full_path: str) -> bytes:
    bucket, obj = split_path(full_path)
    return await get_object_bytes(bucket, obj)


def public_url(full_path: str) -> str:
    """返回 MinIO 公开访问 URL（raw-data/processed-data 已设 public-read）。"""
    return f"{settings.minio_public_url}/{full_path}"
