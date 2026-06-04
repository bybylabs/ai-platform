"""GET /api/augmentation/operations — 返回增强操作列表及参数 schema。"""
from fastapi import APIRouter
from operations import get_operations, operation_to_dict
from response import ok

router = APIRouter()


@router.get("/api/augmentation/operations")
async def list_operations(modality: str | None = None):
    ops = get_operations(modality)
    return ok([operation_to_dict(op) for op in ops])
