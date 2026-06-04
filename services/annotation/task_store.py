"""内存自动标注任务追踪。"""


class TaskStore:
    def __init__(self):
        self._tasks: dict[str, dict] = {}

    def create(self, task_id: str, project_id: str, model_name: str, estimated_count: int) -> None:
        self._tasks[task_id] = {
            "task_id": task_id,
            "project_id": project_id,
            "model_name": model_name,
            "status": "running",
            "progress": 0.0,
            "annotated_count": 0,
            "total_count": estimated_count,
            "error": None,
        }

    def update(self, task_id: str, **kwargs) -> None:
        if task_id in self._tasks:
            self._tasks[task_id].update(kwargs)

    def get(self, task_id: str) -> dict | None:
        return self._tasks.get(task_id)


task_store = TaskStore()
