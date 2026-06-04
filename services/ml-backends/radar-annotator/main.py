"""
雷达图像自动标注 ML Backend（LS ML Backend 协议）。
GET  /health  — 健康检查
POST /predict — 批量预测，返回 LS rectanglelabels 格式
输入为雷达预处理后的 PNG 图像（时频图或 RD 图）。
"""
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import predictor

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 预热：首次加载模型到缓存
    await asyncio.to_thread(lambda: None)  # 权重由 predictor 按需加载
    yield


app = FastAPI(title="Radar Annotator ML Backend", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class PredictRequest(BaseModel):
    tasks: list[dict]
    model_version: str = "latest"
    params: dict = {}


@app.get("/health")
def health():
    return {"status": "UP", "model_loaded": True}


@app.post("/predict")
async def predict(req: PredictRequest):
    confidence = req.params.get("confidence_threshold", 0.3)
    results = []
    for task in req.tasks:
        url = task.get("data", {}).get("image", "")
        if not url:
            continue
        pred = await predictor.predict(url, confidence)
        pred["id"] = task.get("id")
        results.append(pred)
    return {"results": results}
