"""内置模型库定义。"""

MODEL_ZOO = [
    {
        "name": "yolov8n",
        "display_name": "YOLOv8 Nano",
        "task_types": ["detection", "segmentation"],
        "params_count": "3.2M",
        "description": "轻量级检测模型，适合小目标，推荐用于目标检测",
        "default_hyperparams": {
            "epochs": 100, "lr": 0.01, "batch_size": 16,
            "imgsz": 640, "optimizer": "SGD", "momentum": 0.937,
        },
        "supported_compression": ["fp16", "int8", "pruning"],
    },
    {
        "name": "yolov8s",
        "display_name": "YOLOv8 Small",
        "task_types": ["detection", "segmentation"],
        "params_count": "11.2M",
        "description": "均衡型检测模型，精度与速度平衡",
        "default_hyperparams": {
            "epochs": 100, "lr": 0.01, "batch_size": 16, "imgsz": 640,
        },
        "supported_compression": ["fp16", "int8", "pruning"],
    },
    {
        "name": "vit-base-patch16",
        "display_name": "ViT-Base/16",
        "task_types": ["classification"],
        "params_count": "86M",
        "description": "Vision Transformer 基础版，适合分类任务",
        "default_hyperparams": {
            "epochs": 50, "lr": 0.0001, "batch_size": 32,
            "imgsz": 224, "optimizer": "AdamW",
        },
        "supported_compression": ["fp16"],
    },
    {
        "name": "resnet50",
        "display_name": "ResNet-50",
        "task_types": ["classification"],
        "params_count": "25M",
        "description": "经典残差网络，分类任务基准模型",
        "default_hyperparams": {
            "epochs": 100, "lr": 0.001, "batch_size": 64,
            "imgsz": 224, "optimizer": "SGD",
        },
        "supported_compression": ["fp16", "int8", "pruning"],
    },
]

_zoo_by_name = {m["name"]: m for m in MODEL_ZOO}


def get_model_zoo(task_type: str | None = None) -> list[dict]:
    if task_type:
        return [m for m in MODEL_ZOO if task_type in m["task_types"]]
    return MODEL_ZOO


def get_model_info(name: str) -> dict | None:
    return _zoo_by_name.get(name)
