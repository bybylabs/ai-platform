# 各模块 README 汇总

> 实际开发时将各章节内容拆分到对应模块目录的 README.md 和 CLAUDE.md 中。

---

# 模块 1：统一前端（frontend）

## README.md

### 技术栈
React 18 + TypeScript + Ant Design 5.x + Zustand + React Router v6 + Axios

### 目录结构
```
frontend/src/
├── pages/
│   ├── Upload/              # 数据上传（图像/视频/雷达）
│   ├── RadarPreprocess/     # 雷达预处理（参数配置+预览结果）
│   ├── Annotation/          # 标注（项目管理 + Label Studio iframe）
│   ├── Augmentation/        # 数据增强（操作选择+预览+批量）
│   ├── DatasetManager/      # 样本集管理（FiftyOne iframe + 数据集 CRUD）
│   └── Training/
│       ├── ModelBuild/      # 模型构建（model zoo 选择 + 超参配置）
│       ├── TrainJob/        # 训练任务（启动 + WebSocket 实时日志/指标）
│       ├── Evaluate/        # 模型测试（指标展示 + 可视化）
│       ├── Compress/        # 模型轻量化（量化/剪枝 + 对比表格）
│       ├── Deploy/          # 模型部署（启动/停止推理容器）
│       ├── Inference/       # 模型应用（上传图片 + 推理结果展示）
│       └── ModelList/       # 模型管理（版本列表 + 状态管理 + 实验对比）
├── components/
│   ├── Layout/              # 侧边栏导航 + 顶部栏
│   ├── LabelStudioEmbed/    # LS iframe 封装（含风格覆盖 CSS）
│   ├── FiftyOneEmbed/       # FiftyOne iframe 封装
│   ├── SampleCard/          # 样本卡片（缩略图 + 状态标签）
│   ├── MetricChart/         # 训练指标折线图（Recharts）
│   └── TrainingLog/         # WebSocket 训练日志组件
├── services/
│   └── api.ts               # axios 实例，baseURL=http://localhost:8000
└── store/
    ├── sampleStore.ts
    ├── datasetStore.ts
    └── trainingStore.ts
```

### Label Studio 风格统一
```tsx
// LabelStudioEmbed 组件：iframe + CSS 变量覆盖
const LS_STYLE_OVERRIDE = `
  .topbar { display: none !important; }
  :root {
    --primary-color: #1677ff !important;
    --ant-primary-color: #1677ff !important;
  }
`;
// 通过 iframe onLoad 后向 contentDocument 注入 <style>
```

### 本地启动
```bash
cd frontend && npm install && npm start   # :3000
```

## CLAUDE.md（frontend）

- 所有 API 调用经 `src/services/api.ts`，baseURL=`http://localhost:8000`，禁止直接调用微服务端口
- Label Studio iframe src = `http://localhost:8080/projects/{ls_project_id}/data`
- FiftyOne iframe src = `http://localhost:5151`
- WebSocket 地址 = `ws://localhost:8000/api/training/jobs/{id}/log`
- 新增页面必须在 `src/App.tsx` 路由配置中注册
- 使用 Ant Design 组件遵循 `src/App.tsx` ConfigProvider 中的 theme token

---

# 模块 2：主网关（services/gateway）

## README.md

### 技术栈
Python 3.10 + FastAPI + httpx + ffmpeg-python

### 路由转发规则
```
/api/samples/*       → gateway 自身（PostgreSQL + MinIO）
/api/radar/*         → http://radar-preprocess:8002
/api/annotation/*    → http://annotation:8001
/api/augmentation/*  → http://augmentation:8003
/api/datasets/*      → http://dataset-manager:8004
/api/training/*      → http://training-manager:8005
/api/files/*         → MinIO :9000（代理）
WS /api/training/jobs/*/log → training-manager WebSocket 转发
```

### 视频格式检测与转码
```python
# 上传时检测视频格式，非 H.264 mp4 则转码
import ffmpeg
from pathlib import Path

def transcode_to_h264(input_path: Path, output_path: Path):
    """转码为 H.264 mp4，支持双通道等非标格式"""
    ffmpeg.input(str(input_path)).output(
        str(output_path),
        vcodec='libx264', acodec='aac',
        crf=23, preset='fast'
    ).run(overwrite_output=True)
```

### 路由表持久化恢复
```python
# 启动时从 deployment_instances 恢复路由
@app.on_event("startup")
async def restore_routes():
    instances = await db.fetch_all(
        "SELECT name, host_port FROM deployment_instances WHERE status='running'"
    )
    for inst in instances:
        router.add_route(f"/api/training/infer/{inst.name}", inst.host_port)
```

### 本地启动
```bash
conda activate ai-platform
cd services/gateway && uvicorn main:app --reload --port 8000
```

## CLAUDE.md（gateway）

- 文件上传逻辑在 `routers/upload.py`，视频转码在 `utils/transcoder.py`
- 路由转发用 httpx AsyncClient，WebSocket 转发单独处理在 `routers/ws_proxy.py`
- 内部路由注册接口：`POST /internal/routes/register`（仅供 training-manager 调用）
- 路径处理必须用 `pathlib.Path`，禁止字符串拼接

---

# 模块 3：雷达预处理服务（services/radar-preprocess）

## README.md

### 技术栈
Python 3.10 + FastAPI + numpy + scipy + matplotlib + Pillow

### Conda 环境
```bash
conda create -n radar-preprocess python=3.10
pip install fastapi uvicorn numpy scipy matplotlib Pillow minio sqlalchemy psycopg2-binary
```

### 处理类型
- `spectrogram`：STFT 时频图，支持 window_size/overlap/colormap 参数
- `range_doppler`：RD 图，支持 range_bins/doppler_bins 参数

### 数据格式支持
- `.npy`/`.npz`：`np.load()`
- `.mat`：`scipy.io.loadmat()`
- 自定义：实现 `parsers/base_parser.py` 的 `parse(filepath) -> np.ndarray` 接口

## CLAUDE.md（radar-preprocess）

- 每种处理类型对应 `processors/{type}_processor.py`，含 `PARAMS_SCHEMA` 常量
- 处理任务异步执行（FastAPI BackgroundTasks），任务状态存 PostgreSQL `radar_tasks` 表
- 输出图像存 MinIO `processed-data` bucket，更新 samples 表 `processed_path` 和 `status`
- 路径处理用 `pathlib.Path`

---

# 模块 4：标注服务适配层（services/annotation）

## README.md

### 技术栈
Python 3.10 + FastAPI + label-studio-sdk

### Label Studio XML 配置模板
存放在 `label_configs/` 目录：

```xml
<!-- video_detection.xml：视频帧级目标检测 -->
<View>
  <Video name="video" value="$video" framerate="25"/>
  <VideoRectangle name="bbox" toName="video"/>
  <Labels name="label" toName="video">
    <Label value="uav" background="#FF0000"/>
    <Label value="bird" background="#00FF00"/>
  </Labels>
</View>
```

### ML Backend 接入规范
各自动标注模型需实现：
- `POST /predict`：接收 LS task 列表，返回预标注结果
- `GET /health`：健康检查

### Webhook 处理
LS 标注完成后回调 `POST /webhook/label-studio`，适配层解析结果写 PostgreSQL。

## CLAUDE.md（annotation）

- LS SDK 初始化从 `.env` 读取 `LABEL_STUDIO_URL` 和 `LABEL_STUDIO_API_TOKEN`
- 视频任务导入时用视频文件的 MinIO HTTP URL（容器内可直接访问）
- Webhook 结果转换逻辑在 `converters/ls_converter.py`
- 项目创建时写 `label_studio_projects` 表，ls_project_id 只在内部使用

---

# 模块 5：数据增强服务（services/augmentation）

## README.md

### 技术栈
Python 3.10 + FastAPI + Albumentations + numpy + Pillow + opencv-python

### Conda 环境
```bash
conda create -n augmentation python=3.10
pip install fastapi uvicorn albumentations numpy Pillow opencv-python minio sqlalchemy psycopg2-binary
```

### 增强操作分类

**几何变换**（annotation_handling=transform）：
HorizontalFlip、VerticalFlip、Rotate、RandomCrop、ShiftScaleRotate

**颜色/质量**（annotation_handling=copy）：
RandomBrightnessContrast、HueSaturationValue、GaussNoise、GaussianBlur、MotionBlur、CLAHE

**视频增强**：用 `A.ReplayCompose` 保证同一视频所有帧使用相同随机参数

**GAN 增强**（annotation_handling=none）：
调用 gan-augmentor :9104 的 HTTP 接口，生成样本需重新标注

## CLAUDE.md（augmentation）

- 增强操作在 `operations/registry.py` 注册
- 预览临时图存 MinIO `inference-results/preview/`
- 批量增强用 BackgroundTasks，进度存 PostgreSQL `augmentation_tasks` 表
- 几何增强需同步变换标注坐标（读 annotations 表中 content 字段，变换后写回 augmented_samples.annotation_transform）

---

# 模块 6：样本集管理服务（services/dataset-manager）

## README.md

### 技术栈
Python 3.10 + FastAPI + FiftyOne

### Conda 环境
```bash
conda create -n dataset-manager python=3.10
pip install fastapi uvicorn fiftyone sqlalchemy psycopg2-binary minio
```

### FiftyOne 集成
FiftyOne App 作为独立进程在 fiftyone-app 容器中运行（`:5151`），前端 iframe 直接加载，dataset-manager 服务通过 Python 库 API 管理数据集内容，两者共用同一个 MongoDB。

### 数据集导出格式
- COCO：`instances_{split}.json` + 图像目录
- YOLO：每图一个 `.txt` + `data.yaml`
- 自定义：包含样本路径、标注、模态元信息的 JSON

### 主题标签自动识别（预留）
`tag_detectors/` 目录预留接口，实现 `detect_tags(sample_path) -> List[str]`，后期接入分类模型（晴天/雨天/海面背景/单目标/多目标等）。

## CLAUDE.md（dataset-manager）

- FiftyOne Dataset 名称与 PostgreSQL `datasets.fiftyone_dataset_name` 保持同步
- 每次增删样本需同时写 PostgreSQL `dataset_samples` 表和 FiftyOne Dataset
- 数据集导出异步执行，进度和状态写 `dataset_versions.export_status`
- 子数据集构建：从父数据集的 FiftyOne View 筛选后创建新 Dataset

---

# 模块 7：训练管理服务（services/training-manager）

## README.md

### 技术栈
Python 3.10 + FastAPI + MLflow + ONNX Runtime + onnxmltools + torch + docker

### Conda 环境
```bash
conda create -n training-manager python=3.10
pip install fastapi uvicorn mlflow torch onnx onnxruntime onnxmltools docker \
            sqlalchemy psycopg2-binary minio ultralytics timm
```

### 内置 model zoo（training scripts）
```
model_zoo/
├── detection/
│   ├── yolov8_train.py     # YOLOv8 检测/分割
│   └── detr_train.py       # DETR Transformer 检测
├── classification/
│   ├── vit_train.py        # ViT 分类
│   └── resnet_train.py     # ResNet 分类
└── __init__.py             # model zoo 注册表
```

统一命令行接口：
```bash
python yolov8_train.py \
  --data_path /tmp/datasets/{job_id}/ \
  --output_path /tmp/outputs/{job_id}/ \
  --num_classes 3 --epochs 50 --lr 0.001 --batch_size 8 \
  --mlflow_tracking_uri http://mlflow:5000 \
  --mlflow_run_id {run_id}
```

### 轻量化实现
```python
# 量化（INT8）
from onnxruntime.quantization import quantize_dynamic, QuantType
quantize_dynamic(fp32_model_path, int8_model_path, weight_type=QuantType.QInt8)

# 剪枝（非结构化 L1 幅度剪枝）
import torch.nn.utils.prune as prune
for module in model.modules():
    if isinstance(module, torch.nn.Conv2d):
        prune.l1_unstructured(module, name='weight', amount=pruning_ratio)
        prune.remove(module, 'weight')  # 使剪枝永久化
# 剪枝后导出 ONNX

# 蒸馏：预留接口，返回 4002 开发中
```

### 推理容器部署
```python
import docker
client = docker.from_env()
container = client.containers.run(
    image="ai-platform/inference-base:latest",
    environment={"MODEL_PATH": model_minio_path, "TASK_TYPE": task_type},
    ports={"8080/tcp": host_port},
    volumes={"/tmp": {"bind": "/tmp", "mode": "rw"}},
    detach=True, name=f"infer-{instance_name}"
)
```

## CLAUDE.md（training-manager）

- 训练临时目录：`/tmp/datasets/{job_id}/`，完成后清理
- subprocess 启动训练，通过 process_pid 字段支持停止操作
- WebSocket 推送：读 subprocess stdout（日志）+ 轮询 MLflow API（指标）
- 推理容器端口从 PostgreSQL deployment_instances 表查最大 host_port + 1 分配
- 部署完成后调用 gateway `/internal/routes/register` 更新路由
- 路径处理用 `pathlib.Path`

---

# 模块 8：ML Backend 服务群（services/ml-backends）

详见 `docs/algorithm-models.md`。

每个 ML Backend 的 Dockerfile 结构：
```dockerfile
FROM python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
# 模型权重打进镜像（不依赖运行时网络）
COPY weights/ ./weights/
COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "PORT"]
```
