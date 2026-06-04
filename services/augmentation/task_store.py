"""批量增强任务内存追踪（演示阶段，重启后任务状态丢失）。"""
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class BatchTask:
    task_id: str
    status: str = "running"          # running | completed | failed
    total: int = 0
    generated_count: int = 0
    failed_count: int = 0
    gan_samples_need_annotation: int = 0
    error: str | None = None


# 全局任务字典，key=task_id
_tasks: dict[str, BatchTask] = {}


def create_task(total: int) -> BatchTask:
    task_id = str(uuid.uuid4())
    task = BatchTask(task_id=task_id, total=total)
    _tasks[task_id] = task
    return task


def get_task(task_id: str) -> BatchTask | None:
    return _tasks.get(task_id)


def update_task(task_id: str, **kwargs) -> None:
    task = _tasks.get(task_id)
    if task:
        for k, v in kwargs.items():
            setattr(task, k, v)
