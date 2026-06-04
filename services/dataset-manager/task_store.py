"""导出任务内存追踪（演示阶段，重启后状态丢失）。"""
import uuid
from dataclasses import dataclass


@dataclass
class ExportTask:
    task_id: str
    status: str = "exporting"       # exporting | completed | failed
    export_path: str | None = None  # MinIO 路径
    sample_count: int = 0
    error: str | None = None


_tasks: dict[str, ExportTask] = {}


def create_task() -> ExportTask:
    task_id = str(uuid.uuid4())
    task = ExportTask(task_id=task_id)
    _tasks[task_id] = task
    return task


def get_task(task_id: str) -> ExportTask | None:
    return _tasks.get(task_id)


def update_task(task_id: str, **kwargs) -> None:
    task = _tasks.get(task_id)
    if task:
        for k, v in kwargs.items():
            setattr(task, k, v)
