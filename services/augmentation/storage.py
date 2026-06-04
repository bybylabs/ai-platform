"""MinIO 操作封装，所有同步调用用 asyncio.to_thread 包装。"""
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
BUCKET_RESULTS = "inference-results"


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


async def get_presigned_url(bucket: str, object_name: str, expires_hours: int = 24) -> str:
    url = await asyncio.to_thread(
        _client.presigned_get_object,
        bucket, object_name,
        expires=timedelta(hours=expires_hours),
    )
    return url.replace(f"http://{settings.minio_endpoint}", settings.minio_public_url)


async def delete_object(bucket: str, object_name: str) -> None:
    try:
        await asyncio.to_thread(_client.remove_object, bucket, object_name)
    except S3Error:
        pass


def split_path(full_path: str) -> tuple[str, str]:
    """将 'bucket/year/month/file.jpg' 拆分为 (bucket, 'year/month/file.jpg')。"""
    parts = full_path.split("/", 1)
    return parts[0], parts[1]


async def download_from_path(full_path: str) -> bytes:
    """从含 bucket 前缀的完整路径下载文件字节。"""
    bucket, obj = split_path(full_path)
    return await get_object_bytes(bucket, obj)
