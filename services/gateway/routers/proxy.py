"""
反向代理路由：将 /api/{service}/* 转发到对应微服务。
WebSocket 代理：/api/training/jobs/{job_id}/log → training-manager。
动态推理路由：/api/training/infer/{instance_name} → 内存路由表。
"""
import asyncio
import logging
import httpx
import websockets
from fastapi import APIRouter, Request, WebSocket, HTTPException
from fastapi.responses import Response, JSONResponse
from config import settings
from route_table import route_table
from response import err

logger = logging.getLogger(__name__)
router = APIRouter()

# 跳过转发的逐跳头
_HOP_BY_HOP = frozenset({
    "host", "content-length", "transfer-encoding",
    "connection", "keep-alive", "upgrade", "te", "trailer",
})

# 路径前缀 → 后端 base_url 映射
_PROXY_MAP: dict[str, str] = {}


def _build_proxy_map() -> dict[str, str]:
    return {
        "/api/radar":       settings.radar_preprocess_url,
        "/api/annotation":  settings.annotation_url,
        "/api/augmentation": settings.augmentation_url,
        "/api/datasets":    settings.dataset_manager_url,
        "/api/training":    settings.training_manager_url,
    }


async def _forward(request: Request, target_url: str) -> Response:
    client: httpx.AsyncClient = request.app.state.http_client
    headers = {k: v for k, v in request.headers.items() if k.lower() not in _HOP_BY_HOP}
    body = await request.body()
    try:
        resp = await client.request(
            method=request.method,
            url=target_url,
            headers=headers,
            content=body,
        )
        return Response(
            content=resp.content,
            status_code=resp.status_code,
            media_type=resp.headers.get("content-type"),
        )
    except httpx.ConnectError:
        return err(5001, "下游服务暂不可用", status_code=503)
    except httpx.TimeoutException:
        return err(5002, "下游服务超时", status_code=504)


# ── 动态推理接口（必须在通配符路由之前注册）────────────────────────────────
@router.api_route(
    "/api/training/infer/{instance_name}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
)
async def proxy_inference(instance_name: str, request: Request):
    base_url = route_table.get(instance_name)
    if not base_url:
        return err(4404, f"推理服务不存在或未运行: {instance_name}", status_code=404)
    return await _forward(request, f"{base_url}/predict")


# ── WebSocket 代理：训练日志 ──────────────────────────────────────────────
@router.websocket("/api/training/jobs/{job_id}/log")
async def proxy_training_log(websocket: WebSocket, job_id: str):
    await websocket.accept()
    backend_ws_url = (
        settings.training_manager_url.replace("http://", "ws://")
        + f"/api/training/jobs/{job_id}/log"
    )

    try:
        async with websockets.connect(backend_ws_url) as backend_ws:

            async def to_client():
                try:
                    async for msg in backend_ws:
                        await websocket.send_text(msg if isinstance(msg, str) else msg.decode())
                except Exception:
                    pass

            async def to_backend():
                try:
                    async for msg in websocket.iter_text():
                        await backend_ws.send(msg)
                except Exception:
                    pass

            done, pending = await asyncio.wait(
                [asyncio.create_task(to_client()), asyncio.create_task(to_backend())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
    except Exception as e:
        logger.warning("WebSocket 代理异常 job_id=%s: %s", job_id, e)
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


# ── HTTP 通配符代理 ───────────────────────────────────────────────────────
@router.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
)
async def proxy_api(path: str, request: Request):
    full_path = f"/api/{path}"
    proxy_map = _build_proxy_map()

    backend_base = None
    for prefix, base_url in proxy_map.items():
        if full_path.startswith(prefix):
            backend_base = base_url
            break

    if backend_base is None:
        return err(4404, f"路由不存在: {full_path}", status_code=404)

    query = f"?{request.url.query}" if request.url.query else ""
    target = f"{backend_base}{full_path}{query}"
    return await _forward(request, target)
