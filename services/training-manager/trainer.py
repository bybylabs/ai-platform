"""
训练执行逻辑。
subprocess 启动训练脚本，MLflow 记录指标，WebSocket 推送日志。
训练脚本位于 train_scripts/ 目录，按 backbone 分发。
"""
import asyncio
import json
import logging
import os
import signal
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import mlflow
import storage
from config import settings

logger = logging.getLogger(__name__)

# WebSocket 连接注册表：job_id → set of WebSocket connections
_ws_registry: dict[str, set] = {}


def register_ws(job_id: str, ws) -> None:
    _ws_registry.setdefault(job_id, set()).add(ws)


def unregister_ws(job_id: str, ws) -> None:
    _ws_registry.get(job_id, set()).discard(ws)


async def broadcast(job_id: str, msg: dict) -> None:
    """向所有监听该 job 的 WebSocket 连接广播消息。"""
    closed = set()
    for ws in _ws_registry.get(job_id, set()):
        try:
            await ws.send_json(msg)
        except Exception:
            closed.add(ws)
    for ws in closed:
        _ws_registry.get(job_id, set()).discard(ws)


async def download_and_extract_dataset(export_path: str, target_dir: Path) -> Path:
    """从 MinIO 下载数据集 ZIP 并解压到 target_dir，返回解压根目录。"""
    bucket, obj = export_path.split("/", 1)
    zip_bytes = await storage.get_object_bytes(bucket, obj)
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io_obj := __import__("io").BytesIO(zip_bytes)) as zf:
        zf.extractall(target_dir)
    return target_dir


def _build_train_cmd(backbone: str, dataset_dir: Path, cfg: dict) -> list[str]:
    """根据 backbone 构建训练命令行。"""
    hp = cfg.get("hyperparams", {})
    strategy = cfg.get("training_strategy", {})

    if backbone.startswith("yolov8"):
        data_yaml = dataset_dir / "data.yaml"
        cmd = [
            "python", "-m", "scripts.train_yolo",
            "--model", backbone,
            "--data", str(data_yaml),
            "--epochs", str(hp.get("epochs", 100)),
            "--imgsz", str(hp.get("imgsz", 640)),
            "--batch", str(hp.get("batch_size", 16)),
            "--lr0", str(hp.get("lr", 0.01)),
            "--optimizer", hp.get("optimizer", "SGD"),
            "--num-classes", str(cfg.get("num_classes", 1)),
        ]
        if strategy.get("patience"):
            cmd += ["--patience", str(strategy["patience"])]
    elif backbone in ("resnet50", "vit-base-patch16"):
        cmd = [
            "python", "-m", "scripts.train_cls",
            "--model", backbone,
            "--data", str(dataset_dir),
            "--epochs", str(hp.get("epochs", 50)),
            "--imgsz", str(hp.get("imgsz", 224)),
            "--batch-size", str(hp.get("batch_size", 32)),
            "--lr", str(hp.get("lr", 0.001)),
            "--optimizer", hp.get("optimizer", "AdamW"),
            "--num-classes", str(cfg.get("num_classes", 1)),
        ]
    else:
        raise ValueError(f"不支持的 backbone: {backbone}")

    return cmd


async def run_training(
    job_id: str,
    backbone: str,
    dataset_dir: Path,
    config: dict,
    mlflow_run_id: str,
    output_dir: Path,
    on_finish: Any,           # async callback(job_id, success, model_path, best_metric)
) -> int:
    """异步启动训练子进程，实时推送日志，完成后回调。"""
    cmd = _build_train_cmd(backbone, dataset_dir, config)
    env = os.environ.copy()
    env["MLFLOW_TRACKING_URI"] = settings.mlflow_tracking_uri
    env["MLFLOW_RUN_ID"] = mlflow_run_id
    env["OUTPUT_DIR"] = str(output_dir)

    await broadcast(job_id, {
        "type": "log", "level": "info",
        "message": f"启动训练: {' '.join(cmd)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env=env,
        cwd="/app",
    )

    # 记录 PID 供外部停止
    await on_finish(job_id, "pid_update", proc.pid, None)

    best_metric: dict = {}

    # 实时读取训练输出
    while True:
        line_bytes = await proc.stdout.readline()
        if not line_bytes:
            break
        line = line_bytes.decode("utf-8", errors="replace").rstrip()

        # 尝试解析 JSON 指标行（训练脚本约定以 __METRIC__ 前缀输出 JSON）
        if line.startswith("__METRIC__"):
            try:
                metric_data = json.loads(line[len("__METRIC__"):])
                best_metric = metric_data.get("best", best_metric)
                await broadcast(job_id, {
                    "type": "metric",
                    "epoch": metric_data.get("epoch"),
                    "total_epochs": metric_data.get("total_epochs"),
                    "metrics": metric_data.get("metrics", {}),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
            except Exception:
                pass
        else:
            await broadcast(job_id, {
                "type": "log", "level": "info",
                "message": line,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })

    await proc.wait()
    success = proc.returncode == 0

    # 查找生成的模型文件
    model_path = None
    for p in output_dir.glob("**/*.pt"):
        model_path = p
        break

    await on_finish(job_id, "completed" if success else "failed", model_path, best_metric)
    return proc.returncode


def kill_process(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
