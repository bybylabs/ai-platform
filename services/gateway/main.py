import logging
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from route_table import route_table
from routers import health, internal, samples, files, proxy

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 全局 httpx client（单例，连接池复用）
    app.state.http_client = httpx.AsyncClient(timeout=60.0)

    # 从 DB 恢复推理路由表（postgres 未就绪时静默跳过）
    await route_table.recover_from_db()

    logger.info("Gateway 启动完成")
    yield

    await app.state.http_client.aclose()
    logger.info("Gateway 已关闭")


app = FastAPI(
    title="AI Platform Gateway",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册顺序决定路由优先级：具体路由优先于通配符
app.include_router(health.router)
app.include_router(internal.router)
app.include_router(files.router)
app.include_router(samples.router)
app.include_router(proxy.router)   # 最后注册，通配符 /api/{path:path}
