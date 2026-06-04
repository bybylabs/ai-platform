"""内部接口：供 training-manager 在部署推理容器后调用，更新 gateway 内存路由表。"""
from fastapi import APIRouter
from pydantic import BaseModel
from route_table import route_table
from response import ok, err

router = APIRouter(prefix="/internal")


class RouteRegisterBody(BaseModel):
    instance_name: str
    host_port: int


class RouteRemoveBody(BaseModel):
    instance_name: str


@router.post("/routes/register")
async def register_route(body: RouteRegisterBody):
    await route_table.register(body.instance_name, body.host_port)
    return ok({"instance_name": body.instance_name, "host_port": body.host_port})


@router.post("/routes/remove")
async def remove_route(body: RouteRemoveBody):
    await route_table.remove(body.instance_name)
    return ok()
