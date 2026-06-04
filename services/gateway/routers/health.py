"""健康检查接口，汇总所有下游服务和基础设施状态。"""
import asyncio
import httpx
from fastapi import APIRouter, Request
from sqlalchemy import text
from database import AsyncSessionLocal
from config import settings
from response import ok

router = APIRouter()

_SERVICES = {
    "annotation":       lambda s: f"{s.annotation_url}/api/health",
    "radar_preprocess": lambda s: f"{s.radar_preprocess_url}/api/health",
    "augmentation":     lambda s: f"{s.augmentation_url}/api/health",
    "dataset_manager":  lambda s: f"{s.dataset_manager_url}/api/health",
    "training_manager": lambda s: f"{s.training_manager_url}/api/health",
    "label_studio":     lambda s: f"{s.label_studio_url}/health",
    "image_annotator":  lambda s: f"{s.image_annotator_url}/health",
    "video_annotator":  lambda s: f"{s.video_annotator_url}/health",
    "radar_annotator":  lambda s: f"{s.radar_annotator_url}/health",
    "gan_augmentor":    lambda s: f"{s.gan_augmentor_url}/health",
}


async def _check_http(client: httpx.AsyncClient, url: str) -> str:
    try:
        r = await client.get(url, timeout=3.0)
        return "ok" if r.status_code < 500 else "error"
    except Exception:
        return "unavailable"


async def _check_postgres() -> str:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "unavailable"


@router.get("/api/health")
async def health_check(request: Request):
    client: httpx.AsyncClient = request.app.state.http_client

    tasks = {name: _check_http(client, url_fn(settings)) for name, url_fn in _SERVICES.items()}
    tasks["postgres"] = _check_postgres()

    results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    status_map = {}
    for key, result in zip(tasks.keys(), results):
        status_map[key] = result if isinstance(result, str) else "error"

    status_map["gateway"] = "ok"
    return ok(status_map)
