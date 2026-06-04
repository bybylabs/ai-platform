"""样本集管理服务主入口。端口 8004。"""
import os
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import datasets as datasets_router
from routers import samples as samples_router
from routers import export as export_router
from response import ok

logging.basicConfig(level=logging.INFO)

# FiftyOne 需要在 import 前设置数据库 URI
os.environ.setdefault("FIFTYONE_DATABASE_URI", "mongodb://mongodb:27017")


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="Dataset Manager Service", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(datasets_router.router)
app.include_router(samples_router.router)
app.include_router(export_router.router)


@app.get("/api/health")
async def health():
    return ok({"dataset_manager": "ok"})
