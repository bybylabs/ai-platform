import asyncio
from io import BytesIO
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


async def get_object_bytes(bucket: str, object_name: str) -> bytes:
    def _read():
        response = _client.get_object(bucket, object_name)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()
    return await asyncio.to_thread(_read)


async def upload_bytes(bucket: str, object_name: str, data: bytes, content_type: str = "image/png") -> None:
    await asyncio.to_thread(
        _client.put_object,
        bucket, object_name, BytesIO(data), len(data),
        content_type=content_type,
    )
