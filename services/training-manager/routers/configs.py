"""
模型构建配置路由。
GET  /api/training/model-zoo
POST /api/training/configs
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import ModelConfig
from model_zoo import get_model_zoo
from response import ok, err

router = APIRouter()


class CreateConfigRequest(BaseModel):
    name: str
    backbone: str
    task_type: str
    num_classes: int
    input_size: str = "640x640"
    hyperparams: dict = {}
    training_strategy: dict = {}


@router.get("/api/training/model-zoo")
async def list_model_zoo(task_type: str | None = None):
    return ok(get_model_zoo(task_type))


@router.post("/api/training/configs")
async def create_config(req: CreateConfigRequest, db: AsyncSession = Depends(get_db)):
    config = ModelConfig(
        name=req.name,
        backbone=req.backbone,
        task_type=req.task_type,
        num_classes=req.num_classes,
        input_size=req.input_size,
        hyperparams=req.hyperparams,
        training_strategy=req.training_strategy,
    )
    db.add(config)
    await db.commit()
    return ok({"config_id": str(config.id)})
