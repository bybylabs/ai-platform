# API 接口规范文档

> 所有接口均通过 gateway 暴露，前端统一请求 `http://localhost:8000`

---

## 全局约定

**统一响应格式**
```json
{ "code": 0, "message": "success", "data": {} }
```

**分页参数**：`?page=1&page_size=20`

**分页响应 data 格式**
```json
{ "total": 100, "page": 1, "page_size": 20, "items": [] }
```

**ID 约定**：所有对外 ID 均为平台 UUID，LS 内部整数 ID 不对外暴露。

---

## 一、样本管理
*gateway 自身处理*

### 1.1 上传原始文件

```
POST /api/samples/upload
Content-Type: multipart/form-data

Body:
  file: File
  modality: string   # "image" | "video" | "radar"
  name: string       # 可选，默认用文件名

Response data:
{
  "sample_id": "uuid",
  "raw_path": "raw-data/2025/01/xxx.jpg",
  "status": "ready"      # 实际值随模态和格式变化，见下注
}
```

*status 实际返回值：*
- *图像 → `ready`（立即可用）*
- *标准 H.264 mp4 视频 → `ready`*
- *非标准视频格式 → `preprocessing`（后台 FFmpeg 转码中，完成后自动变为 `ready`）*
- *雷达 → `uploaded`（需手动调用 `POST /api/radar/preprocess` 触发预处理）*

### 1.2 获取样本列表

```
GET /api/samples?modality=image&status=annotated&page=1&page_size=20

Response data（分页）:
{
  "items": [{
    "id": "uuid", "name": "xxx.jpg", "modality": "image",
    "status": "annotated",
    "thumbnail_url": "http://localhost:8000/api/files/thumbnail?path=...",
    # 视频模态 thumbnail_url 为 null（不提取视频帧缩略图）
    # 雷达模态：status=ready 且 processed_path 存在时使用 processed_path 生成缩略图
    "created_at": "..."
  }]
}
```

### 1.3 获取样本详情

```
GET /api/samples/{sample_id}

Response data:
{
  "id": "uuid", "name": "xxx.jpg", "modality": "image",
  "raw_path": "...", "processed_path": "...",
  "width": 640, "height": 480, "duration_ms": null,
  "status": "annotated",
  "radar_meta": {},
  "tags": ["sunny", "single_target"],
  "annotations": [{ "id": "uuid", "annotation_type": "manual", ... }]
}
```

### 1.4 删除样本

```
DELETE /api/samples/{sample_id}
```

### 1.5 添加/删除样本标签

```
POST /api/samples/{sample_id}/tags
Body: { "tags": ["sunny", "sea_background"] }

DELETE /api/samples/{sample_id}/tags
Body: { "tags": ["sunny"] }
```

### 1.6 按标签搜索样本

```
GET /api/samples/search?tags=sunny,sea_background&modality=image&page=1&page_size=20
Response data: 分页样本列表
```

---

## 二、雷达预处理
*转发到 radar-preprocess :8002*

### 2.1 执行预处理（异步）

```
POST /api/radar/preprocess
Body:
{
  "sample_id": "uuid",
  "process_types": ["spectrogram", "range_doppler"],
  "params": {
    "spectrogram": { "window_size": 256, "overlap": 0.5, "colormap": "viridis" },
    "range_doppler": { "range_bins": 256, "doppler_bins": 128 }
  }
}
Response data: { "task_id": "uuid", "status": "processing" }
```

### 2.2 查询预处理状态

```
GET /api/radar/preprocess/{task_id}
Response data:
{
  "task_id": "uuid", "status": "completed",
  "results": [{
    "process_type": "spectrogram",
    "output_path": "processed-data/2025/01/xxx_spectrogram.png",
    "preview_url": "http://localhost:8000/api/files/download?path=..."
  }],
  "error": null
}
```

### 2.3 获取支持的处理类型

```
GET /api/radar/process-types
Response data:
[{
  "type": "spectrogram",
  "name": "时频图（STFT）",
  "params_schema": {
    "window_size": { "type": "int", "default": 256, "options": [128, 256, 512] },
    "overlap": { "type": "float", "default": 0.5, "range": [0, 0.9] },
    "colormap": { "type": "select", "default": "viridis", "options": ["viridis", "jet", "gray"] }
  }
}, {
  "type": "range_doppler",
  "name": "距离-多普勒图（RD Map）",
  "params_schema": {
    "range_bins": { "type": "int", "default": 256 },
    "doppler_bins": { "type": "int", "default": 128 }
  }
}]
```

---

## 三、数据标注
*转发到 annotation :8001*

### 3.1 获取标注项目列表

```
GET /api/annotation/projects?dataset_id=uuid&page=1&page_size=20
Response data（分页）:
{
  "items": [{
    "project_id": "uuid", "name": "...", "modality": "image",
    "task_type": "detection",
    "ls_url": "http://localhost:8080/projects/1/data",
    "stats": { "total": 50, "annotated": 30, "auto_annotated": 10 },
    "created_at": "..."
  }]
}
```

### 3.2 创建标注项目

```
POST /api/annotation/projects
Body:
{
  "dataset_id": "uuid",
  "name": "目标检测标注项目-001",
  "modality": "image",       # "image" | "video" | "radar"
  "task_type": "detection",
  "classes": ["uav", "bird", "airplane"]
}
Response data:
{
  "project_id": "uuid",
  "label_config": "<View>...</View>",
  "ls_url": "http://localhost:8080/projects/1/data"
}
```

### 3.3 导入样本到标注项目

```
POST /api/annotation/projects/{project_id}/import
Body:
{
  "sample_ids": ["uuid1", "uuid2"]
  # 图像/视频/雷达统一用 sample_id，视频直接以视频文件 URL 导入 LS
}
Response data:
{ "imported_count": 50, "skipped_count": 2 }
```

### 3.4 触发自动标注

```
POST /api/annotation/projects/{project_id}/auto-annotate
Body:
{
  "model_name": "image-annotator",  # "image-annotator"|"video-annotator"|"radar-annotator"
  "confidence_threshold": 0.5,
  "sample_ids": []    # 空则对全部未标注任务执行
}
Response data: { "task_id": "uuid", "status": "running", "estimated_count": 50 }
```

### 3.5 查询自动标注进度

```
GET /api/annotation/auto-annotate/{task_id}
Response data:
{ "status": "running", "progress": 0.6, "annotated_count": 30, "total_count": 50, "error": null }
```

### 3.6 导出标注结果到平台

```
POST /api/annotation/projects/{project_id}/export
Body: { "include_unreviewed_auto": false }
Response data: { "exported_count": 48, "skipped_count": 2 }
```

### 3.7 获取项目标注统计

```
GET /api/annotation/projects/{project_id}/stats
Response data:
{
  "total_tasks": 50, "annotated": 48, "unannotated": 2,
  "auto_annotated": 20, "auto_reviewed": 15,
  "manually_annotated": 28,
  "class_distribution": { "uav": 120, "bird": 45 }
}
```

---

## 四、数据增强
*转发到 augmentation :8003*

### 4.1 获取增强操作列表

```
GET /api/augmentation/operations?modality=image
Response data:
[{
  "name": "horizontal_flip",
  "display_name": "水平翻转",
  "modality": ["image", "radar"],        # 几何变换操作不支持 video（视频帧级标注坐标无法自动同步）
  "category": "geometric",
  "annotation_handling": "transform",   # transform|copy|none
  "params_schema": {}
}, {
  "name": "brightness_contrast",
  "display_name": "亮度对比度",
  "modality": ["image", "radar"],
  "category": "color",
  "annotation_handling": "copy",
  "params_schema": {
    "brightness_limit": { "type": "float", "default": 0.2, "range": [0, 1] },
    "contrast_limit": { "type": "float", "default": 0.2, "range": [0, 1] }
  }
}, {
  "name": "gan_generate",
  "display_name": "GAN 生成增强（场景迁移）",
  "modality": ["image", "radar"],
  "category": "generative",
  "annotation_handling": "none",
  "params_schema": {
    "style": { "type": "select", "options": ["day2night", "clear2rain", "clear2fog"] },
    "generate_count": { "type": "int", "default": 5, "range": [1, 20] }
  }
}]
```

### 4.2 预览增强效果

```
POST /api/augmentation/preview
Body:
{
  "sample_id": "uuid",
  "pipeline": [
    { "operation": "horizontal_flip", "params": {} },
    { "operation": "brightness_contrast", "params": { "brightness_limit": 0.2 } }
  ]
}
Response data:
{
  "original_url": "http://localhost:8000/api/files/download?path=...",
  "augmented_url": "http://localhost:8000/api/files/download?path=...",
  "applied_operations": ["horizontal_flip", "brightness_contrast"]
}
```

### 4.3 批量执行增强（异步）

```
POST /api/augmentation/batch
Body:
{
  # source 支持两种形式：
  "source": { "type": "dataset", "dataset_id": "uuid" },
  # 或直接指定样本列表：
  # "source": { "type": "samples", "sample_ids": ["uuid1", "uuid2"] },
  "pipeline": [...],
  "repeat_count": 3,
  "output_tag": "aug_v1"
}
Response data: { "task_id": "uuid", "status": "running", "estimated_count": 150 }
```

### 4.4 查询批量增强进度

```
GET /api/augmentation/batch/{task_id}
Response data:
{
  "status": "completed", "progress": 1.0,
  "generated_count": 150, "failed_count": 0,
  "gan_samples_need_annotation": 30
}
```

---

## 五、样本集管理
*转发到 dataset-manager :8004*

### 5.1 创建数据集

```
POST /api/datasets
Body: { "name": "目标检测数据集v1", "description": "...", "modality": "image", "task_type": "detection" }
Response data: { "dataset_id": "uuid", "fiftyone_dataset_name": "uav-det-v1" }
```

### 5.2 获取数据集列表

```
GET /api/datasets?page=1&page_size=20
Response data: 分页列表，含基础信息和样本数统计
```

### 5.3 向数据集添加样本

```
POST /api/datasets/{dataset_id}/samples
Body:
{
  "sample_ids": ["uuid1", "uuid2"],
  "augmented_sample_ids": ["uuid3"],
  "split": "train"
}
# GAN 增强的 status=uploaded 样本会被拒绝，必须先完成标注
Response data:
{
  "added_count": 3,
  "rejected_gan_count": 1,
  "message": "GAN 生成样本（status=uploaded）需先完成标注才能加入数据集"
}
```

### 5.4 获取数据集详情与统计

```
GET /api/datasets/{dataset_id}
Response data:
{
  "id": "uuid", "name": "...", "modality": "image", "task_type": "detection",
  "stats": {
    "total_samples": 500,
    "split": { "train": 400, "val": 50, "test": 50 },
    "annotated_ratio": 0.96,
    "class_distribution": { "uav": 800, "bird": 200 },
    "augmented_count": 200, "original_count": 300,
    "tag_distribution": { "sunny": 300, "rain": 100, "sea_background": 150 }
  }
}
```

### 5.5 获取 FiftyOne 浏览地址

```
GET /api/datasets/{dataset_id}/browse
Response data: { "browse_url": "http://localhost:5151" }
# 前端 iframe 加载此地址
```

### 5.6 样本过滤查询

```
POST /api/datasets/{dataset_id}/samples/filter
Body:
{
  "tags": ["sunny", "sea_background"],
  "annotation_status": "annotated",
  "split": "train",
  "include_augmented": true,
  "page": 1, "page_size": 50
}
Response data: 分页样本列表，含缩略图 URL 和标注摘要
```

### 5.7 从当前数据集构建子数据集

```
POST /api/datasets/{dataset_id}/create-subset
Body:
{
  "name": "目标-雨天-海面背景子集",
  "filter": {
    "tags": ["rain", "sea_background"],
    "annotation_status": "annotated",
    "split": "train"
  },
  "target_split": "train"
}
Response data: { "dataset_id": "uuid（新数据集）", "sample_count": 85 }
```

### 5.8 导出数据集

```
POST /api/datasets/{dataset_id}/export
Body: { "format": "yolo", "split_include": ["train", "val"], "version_name": "v1.0" }
Response data:
{ "version_id": "uuid", "status": "exporting" }
```

### 5.9 查询导出状态

```
GET /api/datasets/export/{version_id}
Response data:
{
  "status": "completed",
  "download_url": "http://localhost:8000/api/files/download?path=...",
  "sample_count": 450
}
```

---

## 六、训练管理
*转发到 training-manager :8005*

### 6.1 获取内置模型库

```
GET /api/training/model-zoo?task_type=detection
Response data:
[{
  "name": "yolov8n",
  "display_name": "YOLOv8 Nano",
  "task_types": ["detection", "segmentation"],
  "params_count": "3.2M",
  "description": "轻量级检测模型，适合小目标，推荐用于目标检测",
  "default_hyperparams": { "epochs": 100, "lr": 0.01, "batch_size": 16, "imgsz": 640,
                           "optimizer": "SGD", "momentum": 0.937 },
  "supported_compression": ["fp16", "int8", "pruning"]
}, {
  "name": "yolov8s",
  "display_name": "YOLOv8 Small",
  "task_types": ["detection", "segmentation"],
  "params_count": "11.2M",
  "description": "均衡型检测模型",
  "default_hyperparams": { "epochs": 100, "lr": 0.01, "batch_size": 16, "imgsz": 640 },
  "supported_compression": ["fp16", "int8", "pruning"]
}, {
  "name": "vit-base-patch16",
  "display_name": "ViT-Base/16",
  "task_types": ["classification"],
  "params_count": "86M",
  "default_hyperparams": { "epochs": 50, "lr": 0.0001, "batch_size": 32, "imgsz": 224, "optimizer": "AdamW" },
  "supported_compression": ["fp16"]
}, {
  "name": "resnet50",
  "display_name": "ResNet-50",
  "task_types": ["classification"],
  "params_count": "25M",
  "default_hyperparams": { "epochs": 100, "lr": 0.001, "batch_size": 64, "imgsz": 224, "optimizer": "SGD" },
  "supported_compression": ["fp16", "int8", "pruning"]
}]
```

### 6.2 创建模型配置

```
POST /api/training/configs
Body:
{
  "name": "目标检测-YOLOv8n",
  "backbone": "yolov8n",
  "task_type": "detection",
  "num_classes": 3,
  "input_size": "640x640",
  "hyperparams": { "epochs": 50, "lr": 0.001, "batch_size": 8, "optimizer": "AdamW" },
  "training_strategy": { "warmup_epochs": 3, "lr_scheduler": "cosine", "early_stopping_patience": 10 }
}
Response data: { "config_id": "uuid" }
```

### 6.3 启动训练任务

```
POST /api/training/jobs
Body: { "model_config_id": "uuid", "dataset_version_id": "uuid", "experiment_name": "uav-det-exp-001" }
Response data: { "job_id": "uuid", "mlflow_run_id": "xxx", "status": "pending" }
```

### 6.4 训练进度（WebSocket）

```
WS /api/training/jobs/{job_id}/log

推送消息（type 字段区分）：
{ "type": "metric", "epoch": 10, "total_epochs": 50,
  "metrics": { "train_loss": 0.35, "val_map50": 0.72 }, "timestamp": "..." }

{ "type": "log", "level": "info", "message": "Epoch 10/50...", "timestamp": "..." }

{ "type": "status", "status": "completed",
  "best_metric": { "map50": 0.82 }, "timestamp": "..." }
```

### 6.5 停止训练任务

```
POST /api/training/jobs/{job_id}/stop
```

### 6.6 获取训练任务详情

```
GET /api/training/jobs/{job_id}
Response data:
{
  "id": "uuid", "status": "completed",
  "model_config": { "backbone": "yolov8n", "task_type": "detection" },
  "dataset_version": { "version": "v1.0", "sample_count": 450 },
  "mlflow_run_id": "xxx",
  "best_metric": { "map50": 0.82 },
  "started_at": "...", "finished_at": "...",
  "artifacts": [{ "id": "uuid", "artifact_type": "pytorch", "model_path": "..." }]
}
```

### 6.7 模型测试评估（异步）

```
POST /api/training/evaluate
Body: { "model_artifact_id": "uuid", "dataset_version_id": "uuid" }
Response data: { "eval_id": "uuid", "status": "running" }
```

### 6.8 获取评估结果

```
GET /api/training/evaluate/{eval_id}
Response data:
{
  "status": "completed",
  "metrics": { "map50": 0.82, "map75": 0.71, "precision": 0.88, "recall": 0.79, "f1": 0.83 },
  "confusion_matrix": [[90, 5], [3, 87]],
  "per_class_metrics": { "uav": { "ap50": 0.85 }, "bird": { "ap50": 0.74 } },
  "visualization_urls": ["http://localhost:8000/api/files/download?path=..."]
}
```

### 6.9 模型轻量化（异步）

```
POST /api/training/compress
Body:
{
  "model_artifact_id": "uuid",
  "method": "quantization",           # "quantization" | "pruning" | "distillation"
  "quantization_type": "int8",        # quantization 专用："fp16" | "int8"
  "pruning_ratio": 0.3,               # pruning 专用：剪枝比例
  "calibration_dataset_version_id": "uuid"   # int8 量化必填
}
Response data: { "task_id": "uuid", "status": "running" }
```

*注：distillation（知识蒸馏）接口预留，当前返回 `{"code": 4002, "message": "蒸馏功能开发中"}`*

### 6.10 查询轻量化结果

```
GET /api/training/compress/{task_id}
Response data:
{
  "status": "completed",
  "original": { "size_mb": 12.5, "latency_ms": 45 },
  "compressed": {
    "artifact_id": "uuid",
    "artifact_type": "onnx_int8",
    "size_mb": 3.2, "latency_ms": 12
  }
}
# 注：map50 / accuracy_drop 不在压缩结果中返回；
# 如需精度对比，请对压缩后的 artifact_id 单独发起 POST /api/training/evaluate。
```

### 6.11 部署模型

```
POST /api/training/deploy
Body: { "model_artifact_id": "uuid", "instance_name": "uav-det-v1" }
Response data:
{ "instance_id": "uuid", "endpoint_path": "/api/training/infer/uav-det-v1",
  "host_port": 18001, "status": "starting" }
```

### 6.12 查询部署实例状态

```
GET /api/training/deploy/{instance_id}
Response data: { "status": "running", "endpoint_path": "...", "host_port": 18001 }
```

### 6.13 停止部署实例

```
POST /api/training/deploy/{instance_id}/stop
```

### 6.14 模型推理应用

```
POST /api/training/infer/{instance_name}
Content-Type: multipart/form-data
Body: file: File

Response data:
{
  "predictions": [
    { "class": "uav", "confidence": 0.92, "bbox": [x1, y1, x2, y2] }
  ],
  "visualization_url": "http://localhost:8000/api/files/download?path=...",
  "inference_time_ms": 15
}
```

### 6.15 获取模型列表

```
GET /api/training/models?status=production&task_type=detection&page=1&page_size=20
Response data: 分页列表，含版本/指标/状态/溯源
```

### 6.16 更新模型状态

```
PATCH /api/training/models/{artifact_id}
Body: { "status": "production" }   # developing|testing|production|archived
```

### 6.17 获取实验列表

```
GET /api/training/experiments?experiment_name=uav-det-exp&page=1&page_size=20
Response data:
{
  "items": [{
    "run_id": "xxx", "job_id": "uuid",
    "config": { "backbone": "yolov8n", "lr": 0.001 },
    "metrics": { "map50": 0.82 },
    "dataset_version": "v1.0",
    "status": "completed", "created_at": "..."
  }]
}
```

---

## 七、公共接口

### 7.1 文件下载

```
GET /api/files/download?path=raw-data/2025/01/xxx.jpg
```

### 7.2 缩略图

```
GET /api/files/thumbnail?path=raw-data/2025/01/xxx.jpg&width=200
```

### 7.3 健康检查

```
GET /api/health
Response data:
{
  "gateway": "ok", "annotation": "ok", "radar_preprocess": "ok",
  "augmentation": "ok", "dataset_manager": "ok", "training_manager": "ok",
  "label_studio": "ok", "image_annotator": "ok", "video_annotator": "ok",
  "radar_annotator": "ok", "gan_augmentor": "ok",
  "postgres": "ok", "mongodb": "ok", "minio": "ok", "mlflow": "ok"
}
```
