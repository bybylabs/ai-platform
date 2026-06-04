"""内存推理路由表，支持运行时注册和 DB 恢复。"""
import asyncio
import logging
from sqlalchemy import text
from database import AsyncSessionLocal
from config import settings

logger = logging.getLogger(__name__)


class RouteTable:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._routes: dict[str, str] = {}  # instance_name -> base_url

    async def register(self, instance_name: str, host_port: int) -> None:
        base_url = f"http://{settings.docker_host_addr}:{host_port}"
        async with self._lock:
            self._routes[instance_name] = base_url
        logger.info("注册推理路由: %s -> %s", instance_name, base_url)

    async def remove(self, instance_name: str) -> None:
        async with self._lock:
            self._routes.pop(instance_name, None)

    def get(self, instance_name: str) -> str | None:
        return self._routes.get(instance_name)

    async def recover_from_db(self) -> None:
        """启动时从 deployment_instances 表恢复 status=running 的路由。"""
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    text("SELECT name, host_port FROM deployment_instances WHERE status = 'running'")
                )
                rows = result.fetchall()
            async with self._lock:
                for name, host_port in rows:
                    if host_port:
                        self._routes[name] = f"http://{settings.docker_host_addr}:{host_port}"
            logger.info("路由表恢复完成，共 %d 条推理路由", len(self._routes))
        except Exception as e:
            # 数据库未就绪时不中断启动，路由表保持空
            logger.warning("路由表恢复失败（DB 未就绪？）: %s", e)


route_table = RouteTable()
