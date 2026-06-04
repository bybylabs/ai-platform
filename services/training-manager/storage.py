"""MinIO 操作封装。"""
import asyncio
from io import BytesIO
from datetime import timedelta
from pathlib import Path
from minio import Minio
from minio.error import S3Error
from config import settings

_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_root_user,
    secret_key=settings.minio_root_password,
    secure=False,
)

BUCKET_DATASETS = "datasets"
BUCKET_MODELS = "models"
BUCKET_RESULTS = "inference-results"


async def upload_bytes(bucket: str, object_name: str, data: bytes, content_type: str = "application/octet-stream") -> None:
    await asyncio.to_thread(
        _client.put_object,
        bucket, object_name, BytesIO(data), len(data),
        content_type=content_type,
    )


async def upload_file(bucket: str, object_name: str, local_path: str) -> None:
    await asyncio.to_thread(_client.fput_object, bucket, object_name, local_path)


async def get_object_bytes(bucket: str, object_name: str) -> bytes:
    def _read():
        response = _client.get_object(bucket, object_name)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()
    return await asyncio.to_thread(_read)


async def download_to_file(bucket: str, object_name: str, local_path: str) -> None:
    await asyncio.to_thread(_client.fget_object, bucket, object_name, local_path)


async def get_presigned_url(bucket: str, object_name: str, expires_hours: int = 72) -> str:
    url = await asyncio.to_thread(
        _client.presigned_get_object,
        bucket, object_name,
        expires=timedelta(hours=expires_hours),
    )
    return url.replace(f"http://{settings.minio_endpoint}", settings.minio_public_url)


async def get_object_size_mb(bucket: str, object_name: str) -> float:
    stat = await asyncio.to_thread(_client.stat_object, bucket, object_name)
    return round(stat.size / 1024 / 1024, 2)


def split_path(full_path: str) -> tuple[str, str]:
    parts = full_path.split("/", 1)
    return parts[0], parts[1]
