"""数据增强服务主入口。端口 8003。"""
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import operations as ops_router
from routers import preview as preview_router
from routers import batch as batch_router
from response import ok

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="Augmentation Service", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ops_router.router)
app.include_router(preview_router.router)
app.include_router(batch_router.router)


@app.get("/api/health")
async def health():
    return ok({"augmentation": "ok"})
