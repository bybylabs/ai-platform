"""训练管理服务主入口。端口 8005。"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from routers import configs as configs_router
from routers import jobs as jobs_router
from routers import evaluate as eval_router
from routers import compress as compress_router
from routers import deploy as deploy_router
from response import ok

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时无需额外初始化，gateway 负责路由恢复
    yield


app = FastAPI(title="Training Manager Service", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(configs_router.router)
app.include_router(jobs_router.router)
app.include_router(eval_router.router)
app.include_router(compress_router.router)
app.include_router(deploy_router.router)


@app.get("/api/health")
async def health():
    return ok({"training_manager": "ok"})
