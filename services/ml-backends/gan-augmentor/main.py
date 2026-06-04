"""
GAN 增强服务（自定义 HTTP 协议，非 LS ML Backend）。
GET  /health   — 健康检查，返回可用风格列表
POST /generate — 对指定 MinIO 路径图像批量生成增强样本
"""
import asyncio
import logging
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import inferencer
import storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="GAN Augmentor Service", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class GenerateRequest(BaseModel):
    image_paths: list[str]      # MinIO 路径列表，格式：bucket/year/month/file.jpg
    style: str                  # day2night / clear2rain / clear2fog
    generate_count: int = 1     # 每张图生成几张（加噪声扰动）


@app.get("/health")
def health():
    return {
        "status": "UP",
        "available_styles": inferencer.AVAILABLE_STYLES,
        "weights_mode": {
            style: "cyclegan" if inferencer.get_generator(style) is not None else "pil_fallback"
            for style in inferencer.AVAILABLE_STYLES
        },
    }


@app.post("/generate")
async def generate(req: GenerateRequest):
    if req.style not in inferencer.AVAILABLE_STYLES:
        return {
            "code": 4001,
            "message": f"不支持的风格: {req.style}，支持: {inferencer.AVAILABLE_STYLES}",
            "data": None,
        }

    count = min(max(req.generate_count, 1), 20)
    year = datetime.now(timezone.utc).strftime("%Y")
    month = datetime.now(timezone.utc).strftime("%m")

    generated_paths = []

    async def _process_one(minio_path: str, idx: int):
        try:
            img_bytes = await storage.download_image_bytes(minio_path)
            import numpy as np
            from PIL import Image
            from io import BytesIO
            img_arr = np.array(Image.open(BytesIO(img_bytes)).convert("RGB"))

            for i in range(count):
                out_arr = await asyncio.to_thread(inferencer.generate_one, img_arr, req.style)
                out_bytes = await asyncio.to_thread(inferencer.image_to_bytes, out_arr)

                uid = uuid.uuid4().hex[:8]
                obj_name = f"{year}/{month}/{uid}_{req.style}_{i:03d}.jpg"
                saved_path = await storage.upload_bytes(obj_name, out_bytes)
                generated_paths.append(saved_path)
        except Exception as e:
            logger.error("处理图像失败 %s: %s", minio_path, e)

    tasks = [_process_one(p, i) for i, p in enumerate(req.image_paths)]
    await asyncio.gather(*tasks)

    return {
        "code": 0,
        "message": "success",
        "data": {
            "generated_paths": generated_paths,
            "count": len(generated_paths),
            "style": req.style,
            "note": "GAN 生成样本不继承标注，需重新标注后才能加入训练数据集",
        },
    }
