"""
Label Studio REST API 封装（使用 httpx）。
client 在 main.py lifespan 中初始化和关闭。
"""
import logging
import httpx
from config import settings

logger = logging.getLogger(__name__)


class LabelStudioClient:
    def __init__(self):
        self._client: httpx.AsyncClient | None = None

    def init(self) -> None:
        self._client = httpx.AsyncClient(
            base_url=settings.label_studio_url,
            headers={"Authorization": f"Token {settings.label_studio_api_token}"},
            timeout=30.0,
        )

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # ── 项目 ──────────────────────────────────────────────────────────────

    async def create_project(self, title: str, label_config: str) -> dict:
        resp = await self._client.post("/api/projects", json={"title": title, "label_config": label_config})
        resp.raise_for_status()
        return resp.json()

    async def get_project(self, ls_project_id: int) -> dict:
        resp = await self._client.get(f"/api/projects/{ls_project_id}")
        resp.raise_for_status()
        return resp.json()

    # ── 任务导入 ──────────────────────────────────────────────────────────

    async def import_tasks(self, ls_project_id: int, tasks: list[dict]) -> dict:
        """批量导入 LS Task，tasks 格式：[{"data": {"image": "url"}}]"""
        resp = await self._client.post(
            f"/api/projects/{ls_project_id}/import",
            json=tasks,
        )
        resp.raise_for_status()
        return resp.json()

    async def get_tasks(self, ls_project_id: int, page_size: int = 1000) -> list[dict]:
        """获取项目的所有任务（含 data 字段）。"""
        resp = await self._client.get(
            "/api/tasks",
            params={"project": ls_project_id, "page_size": page_size, "fields": "all"},
        )
        resp.raise_for_status()
        data = resp.json()
        # LS 返回可能是列表或 {"tasks": [...], "total": n}
        if isinstance(data, list):
            return data
        return data.get("tasks", [])

    async def get_task(self, task_id: int) -> dict:
        resp = await self._client.get(f"/api/tasks/{task_id}")
        resp.raise_for_status()
        return resp.json()

    # ── 预测（auto-annotate 写入） ─────────────────────────────────────────

    async def create_prediction(
        self, task_id: int, result: list, score: float, model_version: str
    ) -> dict:
        resp = await self._client.post("/api/predictions", json={
            "task": task_id,
            "result": result,
            "score": score,
            "model_version": model_version,
        })
        resp.raise_for_status()
        return resp.json()

    # ── 标注导出 ──────────────────────────────────────────────────────────

    async def get_annotations_for_project(self, ls_project_id: int) -> list[dict]:
        """获取项目所有已完成的标注。"""
        tasks = await self.get_tasks(ls_project_id)
        annotations = []
        for task in tasks:
            for ann in task.get("annotations", []):
                annotations.append({"task": task, "annotation": ann})
        return annotations

    # ── Webhook ───────────────────────────────────────────────────────────

    async def setup_webhook(self, ls_project_id: int, webhook_url: str) -> dict:
        resp = await self._client.post("/api/webhooks", json={
            "project": ls_project_id,
            "url": webhook_url,
            "send_payload": True,
            "send_for_all_actions": False,
            "actions": ["ANNOTATION_CREATED", "ANNOTATION_UPDATED"],
            "is_active": True,
        })
        resp.raise_for_status()
        return resp.json()


ls_client = LabelStudioClient()
