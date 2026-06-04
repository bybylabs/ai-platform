import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from label_studio_client import ls_client
from routers import auto_annotate, export, projects, webhook

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ls_client.init()
    logger.info("Annotation 服务启动完成")
    yield
    await ls_client.close()
    logger.info("Annotation 服务已关闭")


app = FastAPI(title="Annotation Service", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(auto_annotate.router)
app.include_router(export.router)
app.include_router(webhook.router)


@app.get("/api/health")
async def health():
    return {"code": 0, "message": "success", "data": {"status": "ok", "service": "annotation"}}
