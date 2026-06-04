"""内存任务追踪。demo 阶段服务重启后任务状态丢失，可接受。"""


class TaskStore:
    def __init__(self):
        self._tasks: dict[str, dict] = {}

    def create(self, task_id: str, sample_id: str, process_types: list[str]) -> None:
        self._tasks[task_id] = {
            "task_id": task_id,
            "sample_id": sample_id,
            "process_types": process_types,
            "status": "processing",
            "results": [],
            "error": None,
        }

    def update(self, task_id: str, **kwargs) -> None:
        if task_id in self._tasks:
            self._tasks[task_id].update(kwargs)

    def get(self, task_id: str) -> dict | None:
        return self._tasks.get(task_id)


task_store = TaskStore()
