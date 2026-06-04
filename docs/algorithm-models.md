# 算法模型规范文档

> 本文档定义平台中所有算法模型的开发规范、接口协议和选型说明。
> 所有算法模型均以开源算法为基础实现，保证功能可演示。后期可替换为更先进的自研算法。
> 目标任务：目标检测，需考虑目标"低、慢、小"特点和复杂背景（海面、城市、山地等）。

---

## 一、算法模型总览

| 模型 | 用途 | 基础算法 | 服务端口 | 接口类型 |
|---|---|---|---|---|
| image-annotator | 图像自动标注 | YOLOv8n + SAHI | 9101 | LS ML Backend |
| video-annotator | 视频自动标注 | YOLOv8n + ByteTrack | 9102 | LS ML Backend |
| radar-annotator | 雷达图像自动标注 | YOLOv8n | 9103 | LS ML Backend |
| gan-augmentor | GAN 生成增强 | CycleGAN（预训练推理） | 9104 | 自定义 HTTP |

---

## 二、Label Studio ML Backend 协议规范

所有自动标注模型（image/video/radar-annotator）必须实现以下接口：

### 2.1 健康检查

```
GET /health

Response:
{ "status": "UP", "model_loaded": true }
```

### 2.2 预测接口

```
POST /predict

Request Body（Label Studio 标准格式）:
{
  "tasks": [
    {
      "id": 1,
      "data": {
        "image": "http://minio:9000/raw-data/2025/01/xxx.jpg"
        # 视频任务：
        # "video": "http://minio:9000/raw-data/2025/01/xxx.mp4"
      }
    }
  ],
  "model_version": "latest",
  "params": {
    "confidence_threshold": 0.5
  }
}

Response Body（Label Studio 标准预标注格式）:
{
  "results": [
    {
      "id": 1,
      "result": [
        {
          "id": "bbox_001",
          "type": "rectanglelabels",
          "from_name": "bbox",
          "to_name": "image",
          "original_width": 640,
          "original_height": 480,
          "value": {
            "x": 10.5,      # 百分比坐标
            "y": 20.3,
            "width": 5.2,
            "height": 8.1,
            "rotation": 0,
            "rectanglelabels": ["uav"]
          },
          "score": 0.92
        }
      ],
      "score": 0.92,
      "model_version": "yolov8n-v1"
    }
  ]
}
```

*注：坐标使用百分比（0-100），不是像素值。这是 Label Studio 的要求。*

### 2.3 视频预标注格式（video-annotator 专用）

```json
{
  "results": [{
    "id": 1,
    "result": [
      {
        "id": "track_001",
        "type": "videorectangle",
        "from_name": "bbox",
        "to_name": "video",
        "value": {
          "framesCount": 150,
          "duration": 5.0,
          "sequence": [
            { "frame": 0, "x": 45.2, "y": 32.1, "width": 4.5, "height": 6.2,
              "time": 0.0, "enabled": true, "rotation": 0 },
            { "frame": 10, "x": 46.1, "y": 31.8, "width": 4.5, "height": 6.2,
              "time": 0.4, "enabled": true, "rotation": 0 }
          ],
          "labels": ["uav"]
        },
        "score": 0.88
      }
    ]
  }]
}
```

---

## 三、图像自动标注模型（image-annotator）

### 3.1 算法选型

**YOLOv8n + SAHI（Sliced Inference）**

- **YOLOv8n**：轻量级目标检测，3.2M 参数，适合实时推理
- **SAHI**：切片推理框架，将大图切成小片分别检测再合并，对小目标效果显著提升
  - 原理：特定小目标在图像中通常只占几十像素，SAHI 通过切片放大局部区域，使小目标在切片中变为相对较大的目标
  - 推荐切片参数：slice_height=512, slice_width=512, overlap_ratio=0.2

### 3.2 权重说明

演示阶段使用 COCO 预训练权重（能检测 person/bird 等，特定小目标检测效果有限但能跑通流程）。后期替换为在指定数据集上微调的权重。

权重文件放置：`services/ml-backends/image-annotator/weights/yolov8n.pt`

### 3.3 实现要点

```python
from ultralytics import YOLO
from sahi import AutoDetectionModel
from sahi.predict import get_sliced_prediction

model = AutoDetectionModel.from_pretrained(
    model_type="ultralytics",
    model_path="weights/yolov8n.pt",
    confidence_threshold=0.3,
    device="cuda:0"  # CPU 降级：device="cpu"
)

def predict(image_url, confidence_threshold=0.5):
    result = get_sliced_prediction(
        image_url,
        model,
        slice_height=512, slice_width=512,
        overlap_height_ratio=0.2, overlap_width_ratio=0.2
    )
    # 转换为 LS 百分比坐标格式
    return convert_to_ls_format(result, confidence_threshold)
```

### 3.4 Conda 环境

```bash
conda create --prefix D:/Projects/AIplatform/.envs/image-annotator python=3.10
conda activate D:/Projects/AIplatform/.envs/image-annotator
pip install ultralytics sahi fastapi uvicorn
```

---

## 四、视频自动标注模型（video-annotator）

### 4.1 算法选型

**YOLOv8n + ByteTrack（通过 boxmot 库集成）**

- **YOLOv8n**：逐帧检测
- **ByteTrack**：多目标跟踪算法，基于检测框的运动关联，对遮挡和低置信度目标鲁棒
  - 适合指定场景：目标运动轨迹相对平滑，ByteTrack 关联效果好
  - 输出包含跟踪 ID，转换为 LS 的 sequence 格式（关键帧序列）

### 4.2 处理流程

```
视频文件 URL
  → 下载到临时目录（或流式读取）
  → 逐帧解码（opencv VideoCapture）
  → YOLOv8n 检测每帧的目标框
  → ByteTrack 关联跨帧轨迹（分配跟踪 ID）
  → 按跟踪 ID 生成 LS videorectangle sequence
  → 关键帧抽取（每 N 帧取一个关键帧，降低标注量）
  → 返回 LS 预标注格式
```

### 4.3 关键帧策略

不输出所有帧，只输出关键帧（每 5 帧取一个），LS 在关键帧之间自动插值（interpolation）。这与 LS 的"补帧"功能匹配。

### 4.4 实现要点

```python
from ultralytics import YOLO
from boxmot import ByteTrack
import cv2
from pathlib import Path

model = YOLO("weights/yolov8n.pt")
tracker = ByteTrack()

def predict_video(video_url, confidence_threshold=0.5, keyframe_interval=5):
    # 下载视频到临时路径
    tmp_path = download_video(video_url)
    cap = cv2.VideoCapture(str(tmp_path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    
    all_tracks = {}  # track_id -> [keyframe, ...]
    frame_idx = 0
    
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        
        # 检测
        detections = model(frame, conf=confidence_threshold)[0]
        # 跟踪
        tracks = tracker.update(detections.boxes.data, frame)
        
        # 仅保存关键帧
        if frame_idx % keyframe_interval == 0:
            for track in tracks:
                track_id = int(track[4])
                if track_id not in all_tracks:
                    all_tracks[track_id] = []
                all_tracks[track_id].append({
                    "frame": frame_idx,
                    "time": frame_idx / fps,
                    "bbox": track[:4].tolist(),  # x1,y1,x2,y2 像素
                    "width": frame.shape[1],
                    "height": frame.shape[0]
                })
        frame_idx += 1
    
    cap.release()
    Path(tmp_path).unlink()  # 清理临时文件
    return convert_tracks_to_ls_format(all_tracks)
```

### 4.5 Conda 环境

```bash
conda create --prefix D:/Projects/AIplatform/.envs/video-annotator python=3.10
conda activate D:/Projects/AIplatform/.envs/video-annotator
pip install ultralytics boxmot opencv-python fastapi uvicorn requests
```

---

## 五、雷达图像自动标注模型（radar-annotator）

### 5.1 算法选型

**YOLOv8n（针对时频图/RD图）**

- 雷达时频图/RD图本质是灰度/伪彩色图像，可直接用图像检测模型处理
- 使用 COCO 预训练权重作为起点，演示阶段效果有限但可跑通流程
- 后期需在实际雷达图像数据集上微调

### 5.2 与图像标注模型的区别

- 不使用 SAHI：雷达图像通常分辨率较低（256x256 或 512x512），目标相对明显，无需切片
- 图像预处理：确保输入为 3 通道 RGB（灰度图转 RGB），归一化到 0-255

### 5.3 实现要点

```python
from ultralytics import YOLO
import cv2
import numpy as np

model = YOLO("weights/yolov8n.pt")

def predict(image_path_or_url, confidence_threshold=0.3):
    img = load_and_preprocess(image_path_or_url)
    # 雷达图像可能是单通道，转为 3 通道
    if len(img.shape) == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    result = model(img, conf=confidence_threshold)[0]
    return convert_to_ls_format(result, img.shape)
```

### 5.4 Conda 环境

```bash
conda create --prefix D:/Projects/AIplatform/.envs/radar-annotator python=3.10
conda activate D:/Projects/AIplatform/.envs/radar-annotator
pip install ultralytics opencv-python numpy fastapi uvicorn requests
```

---

## 六、GAN 增强服务（gan-augmentor）

### 6.1 算法选型

**CycleGAN（预训练模型，仅推理）**

- 非配对图像风格迁移，适合场景增强（晴天→雨天、白天→夜晚等）
- 不需要配对训练数据，不涉及现场训练，直接加载预训练权重推理
- 雷达图像增强：同样可用 CycleGAN 做不同信噪比之间的迁移

### 6.2 接口规范（自定义 HTTP，非 LS ML Backend）

```
GET /health
Response: { "status": "UP", "available_styles": ["day2night", "clear2rain", "clear2fog"] }

POST /generate
Body:
{
  "image_paths": ["minio/raw-data/xxx.jpg", ...],  # MinIO 路径列表
  "style": "clear2rain",
  "generate_count": 5   # 每张图生成几张（CycleGAN 为确定性模型，count > 1 时加噪声扰动）
}
Response:
{
  "generated_paths": ["minio/augmented-data/xxx_rain_001.jpg", ...],
  "count": 5
}
```

### 6.3 预训练权重来源

- 使用 [junyanz/pytorch-CycleGAN-and-pix2pix](https://github.com/junyanz/pytorch-CycleGAN-and-pix2pix) 的预训练权重
- 可用预训练风格：horse2zebra、apple2orange、summer2winter 等（演示阶段）
- 本场景专用风格（晴→雨、白天→夜晚）需要后期收集配对/非配对数据训练

权重文件放置：`services/ml-backends/gan-augmentor/weights/{style_name}/`

### 6.4 实现要点

```python
import torch
from pathlib import Path

class CycleGANInferencer:
    def __init__(self, style: str, weights_dir: Path):
        self.generator = self._load_generator(weights_dir / style / "G_AB.pth")
    
    def generate(self, image: np.ndarray) -> np.ndarray:
        """单张图像推理，输入输出均为 HxWx3 RGB numpy 数组"""
        tensor = self._preprocess(image)
        with torch.no_grad():
            output = self.generator(tensor)
        return self._postprocess(output)
    
    def generate_with_noise(self, image: np.ndarray, noise_std=0.05) -> np.ndarray:
        """加微小噪声扰动，使同一输入产生略有差异的多个输出"""
        noisy = image + np.random.normal(0, noise_std * 255, image.shape).astype(np.float32)
        return self.generate(np.clip(noisy, 0, 255).astype(np.uint8))
```

### 6.5 Conda 环境

```bash
conda create --prefix D:/Projects/AIplatform/.envs/gan-augmentor python=3.10
conda activate D:/Projects/AIplatform/.envs/gan-augmentor
pip install torch torchvision fastapi uvicorn numpy Pillow minio
```

---

## 七、model zoo 训练脚本规范

training-manager 中内置的训练脚本必须遵循以下统一接口：

### 7.1 命令行参数规范

所有训练脚本必须接受以下标准参数：

```python
import argparse
from pathlib import Path

parser = argparse.ArgumentParser()
# 必填
parser.add_argument('--data_path', type=Path, required=True, help='数据集解压目录')
parser.add_argument('--output_path', type=Path, required=True, help='模型输出目录')
parser.add_argument('--num_classes', type=int, required=True)
parser.add_argument('--task_type', type=str, required=True,
                    choices=['detection', 'classification', 'segmentation'])
parser.add_argument('--mlflow_tracking_uri', type=str, required=True)
parser.add_argument('--mlflow_run_id', type=str, required=True)

# 超参数
parser.add_argument('--epochs', type=int, default=100)
parser.add_argument('--lr', type=float, default=0.01)
parser.add_argument('--batch_size', type=int, default=16)
parser.add_argument('--imgsz', type=int, default=640)
parser.add_argument('--optimizer', type=str, default='SGD')
parser.add_argument('--warmup_epochs', type=int, default=3)
parser.add_argument('--patience', type=int, default=10, help='early stopping patience')
```

### 7.2 输出规范

训练脚本必须：
1. 向 stdout 输出结构化日志（JSON 格式，便于 WebSocket 解析）
2. 通过 MLflow 记录每个 epoch 的指标
3. 将最佳模型保存到 `{output_path}/best.pt`

```python
import json
import mlflow
import sys

# stdout 输出格式（training-manager 解析）
def log_metric(epoch, total_epochs, metrics):
    print(json.dumps({
        "type": "metric",
        "epoch": epoch,
        "total_epochs": total_epochs,
        "metrics": metrics
    }), flush=True)

def log_message(level, message):
    print(json.dumps({
        "type": "log",
        "level": level,
        "message": message
    }), flush=True)

# MLflow 记录
with mlflow.start_run(run_id=args.mlflow_run_id):
    for epoch in range(args.epochs):
        # 训练逻辑...
        metrics = {"train_loss": loss, "val_map50": map50}
        mlflow.log_metrics(metrics, step=epoch)
        log_metric(epoch + 1, args.epochs, metrics)
    
    # 保存最佳模型
    best_model_path = args.output_path / "best.pt"
    # ...保存逻辑...
    mlflow.log_artifact(str(best_model_path))
```

### 7.3 数据集目录结构规范

数据集解压后必须符合以下结构（training-manager 的 subprocess 调用依赖此结构）：

**YOLO 格式**：
```
{data_path}/
├── data.yaml          # 类别定义和路径配置
├── images/
│   ├── train/
│   ├── val/
│   └── test/
└── labels/
    ├── train/
    ├── val/
    └── test/
```

**COCO 格式**：
```
{data_path}/
├── annotations/
│   ├── instances_train.json
│   ├── instances_val.json
│   └── instances_test.json
└── images/
    ├── train/
    ├── val/
    └── test/
```

---

## 八、推理服务容器基础镜像规范

部署时 Docker SDK 启动的推理容器基于 `ai-platform/inference-base:latest` 镜像：

### 8.1 镜像规范

```dockerfile
# inference-base/Dockerfile
FROM python:3.10-slim
RUN pip install fastapi uvicorn torch onnxruntime Pillow opencv-python numpy
WORKDIR /app
COPY inference_server.py .
# 推理入口：根据环境变量加载模型并提供 /predict 接口
CMD ["uvicorn", "inference_server:app", "--host", "0.0.0.0", "--port", "8080"]
```

### 8.2 推理服务环境变量

| 变量 | 说明 |
|---|---|
| MODEL_PATH | MinIO 模型文件路径（服务启动时从 MinIO 下载） |
| TASK_TYPE | detection / classification / segmentation |
| NUM_CLASSES | 类别数 |
| INPUT_SIZE | 输入尺寸（如 640） |
| MINIO_ENDPOINT | MinIO 地址 |
| MINIO_ACCESS_KEY | MinIO 访问密钥 |
| MINIO_SECRET_KEY | MinIO 密钥 |

### 8.3 推理接口规范

```
POST /predict
Content-Type: multipart/form-data
Body: file: File

Response:
{
  "predictions": [
    { "class": "uav", "confidence": 0.92, "bbox": [x1, y1, x2, y2] }
  ],
  "inference_time_ms": 15
}

GET /health
Response: { "status": "UP", "model_loaded": true, "task_type": "detection" }
```

---

## 九、算法替换说明

所有算法均设计为可替换：

1. **自动标注模型替换**：在对应 ML Backend 服务中修改 `predict()` 函数实现，保持接口格式不变
2. **GAN 增强模型替换**：在 gan-augmentor 中添加新的 `{style_name}` 目录和权重，在 `available_styles` 中注册
3. **训练 model zoo 扩展**：在 `training-manager/model_zoo/` 添加新的训练脚本，在 `__init__.py` 注册（声明 backbone name、支持的 task_type、默认超参数）
4. **推理服务模型替换**：inference-base 镜像支持 PyTorch 和 ONNX Runtime，model_artifacts 的 artifact_type 决定加载方式
