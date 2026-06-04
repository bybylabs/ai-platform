"""MinIO 操作封装（gan-augmentor 专用）。"""
import asyncio
from io import BytesIO
from minio import Minio
from config import settings

_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_root_user,
    secret_key=settings.minio_root_password,
    secure=False,
)

BUCKET_RAW = "raw-data"
BUCKET_AUGMENTED = "augmented-data"


def _parse_minio_path(url: str) -> tuple[str, str]:
    """'http://minio:9000/raw-data/2026/06/abc.jpg' → ('raw-data', '2026/06/abc.jpg')"""
    path = url.replace(f"http://{settings.minio_endpoint}/", "", 1)
    bucket, obj = path.split("/", 1)
    return bucket, obj


def _internal_url(url: str) -> str:
    return url.replace(settings.minio_public_url, f"http://{settings.minio_endpoint}")


async def download_image_bytes(minio_path: str) -> bytes:
    """minio_path: 'raw-data/2026/06/abc.jpg' → bytes"""
    bucket, obj = minio_path.split("/", 1)

    def _read():
        resp = _client.get_object(bucket, obj)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()

    return await asyncio.to_thread(_read)


async def upload_bytes(object_name: str, data: bytes) -> str:
    """上传到 augmented-data，返回 MinIO 路径（含 bucket 前缀）。"""
    await asyncio.to_thread(
        _client.put_object,
        BUCKET_AUGMENTED, object_name, BytesIO(data), len(data),
        content_type="image/jpeg",
    )
    return f"augmented-data/{object_name}"
