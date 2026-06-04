# 系统架构设计文档

---

## 一、整体架构图

```
┌──────────────────────────────────────────────────────────────┐
│                      浏览器（用户）                            │
│               统一 React 前端门户 :3000                        │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌──────────────────┐   │
│  │数据上传  │ │ 标注页面 │ │ 增强页面 │ │   样本集管理页    │   │
│  └─────────┘ └─────────┘ └─────────┘ └──────────────────┘   │
│  ┌────────────────────────────────────────────────────────┐  │
│  │           模型训练管理页面（多子页）                      │  │
│  │  构建 | 训练 | 测试 | 轻量化 | 部署 | 应用 | 管理        │  │
│  └────────────────────────────────────────────────────────┘  │
└──────────────────────────┬───────────────────────────────────┘
                           │ HTTP/REST + WebSocket
┌──────────────────────────▼───────────────────────────────────┐
│             主网关 gateway :8000（FastAPI）                    │
│    路由转发 / CORS / 请求日志 / 路由表持久化恢复 / FFmpeg 转码  │
└──┬──────────┬──────────┬─────────┬──────────┬────────────────┘
   │          │          │         │          │
   ▼          ▼          ▼         ▼          ▼
┌──────┐ ┌────────┐ ┌───────┐ ┌───────┐ ┌──────────────┐
│雷达   │ │标注适配│ │ 增强  │ │样本集 │ │  训练管理    │
│预处理 │ │层:8001 │ │:8003  │ │管理   │ │  :8005       │
│:8002 │ └───┬────┘ └───┬───┘ │:8004  │ └──────┬───────┘
└──┬───┘     │          │     └───┬───┘         │
   │         ▼          │         │              ▼
   │   ┌──────────┐     │         ▼        ┌──────────┐
   │   │  Label   │     │   ┌──────────┐   │  MLflow  │
   │   │  Studio  │     │   │ FiftyOne │   │  :5000   │
   │   │  :8080   │     │   │ App:5151 │   └──────────┘
   │   └────┬─────┘     │   │(iframe)  │
   │        │           │   └──────────┘
   │        ▼           │
   │  ┌───────────────────────────────┐
   │  │     ML Backend 服务群          │
   │  │  image-annotator  :9101       │
   │  │  video-annotator  :9102       │
   │  │  radar-annotator  :9103       │
   │  └───────────────────────────────┘
   │
   │         ┌──────────────────────────────────┐
   │         │     GAN 增强服务 :9104            │
   │         │  （CycleGAN 预训练推理）           │
   └─────────┴──────────────────────────────────┘
                          │
        ┌─────────────────┼──────────────────┐
        ▼                 ▼                  ▼
  ┌──────────┐      ┌──────────┐      ┌──────────┐
  │PostgreSQL│      │  MinIO   │      │ MongoDB  │
  │  :5432   │      │  :9000   │      │  :27017  │
  │ 元数据   │      │ 文件存储  │      │FiftyOne  │
  └──────────┘      └──────────┘      │ 内部数据 │
                                      └──────────┘
```

---

## 二、各服务职责说明

### 2.1 统一前端（frontend）

- 技术栈：React 18 + TypeScript + Ant Design 5.x + Zustand + React Router v6
- 所有 API 请求经过 gateway（`http://localhost:8000`），不直接访问微服务端口
- **标注页面**：iframe 嵌入 Label Studio（`:8080`），CSS 变量覆盖统一风格，隐藏 LS 顶部导航
- **样本集管理页**：iframe 嵌入 FiftyOne App（`:5151`）
- 训练日志通过 WebSocket 实时展示
- 生产构建产物部署为 Nginx 静态服务

### 2.2 主网关（gateway）

- 技术栈：FastAPI + httpx + ffmpeg-python
- 职责：
  - 路由转发（反向代理各微服务）
  - CORS 统一处理
  - 请求日志
  - **文件上传处理**：接收文件 → 检测格式 → 非标视频调用 FFmpeg 转码为 H.264 mp4 → 上传 MinIO → 写 PostgreSQL samples 表
  - **路由表持久化恢复**：启动时从 PostgreSQL `deployment_instances` 表读取 status=running 的推理服务，恢复内存路由表
  - 演示阶段：鉴权占位（直通）

### 2.3 雷达预处理服务（radar-preprocess）

- 技术栈：FastAPI + numpy + scipy + matplotlib
- 支持输入：`.npy`/`.npz`（直接加载）、`.mat`（scipy.io.loadmat）、自定义格式（预留 parser 接口）
- 处理类型：
  - STFT → 时频图（png）
  - Range-Doppler 处理 → RD 图（png）
- 异步执行，任务状态存 PostgreSQL，结果写 MinIO `processed-data` bucket

### 2.4 标注服务适配层（annotation）

- 技术栈：FastAPI + label-studio-sdk
- Label Studio 本体独立 Docker 容器运行（`:8080`）
- 职责：
  - 创建/管理 Label Studio 项目（按模态自动生成对应 XML label config）
  - 将 MinIO 文件 URL 导入为 LS Task（图像/视频直接用 URL，雷达用 processed_path）
  - 触发自动标注：调用对应 ML Backend，预标注结果写入 LS
  - 接收 LS Webhook，将标注结果转换为平台格式写入 PostgreSQL
- **视频标注说明**：视频文件直接以 URL 形式导入 LS，用户在 LS 播放器内做帧级标注，支持关键帧插值（补帧）和自动标注结果展示

**Label Studio XML label config 模板**（按模态+任务类型，存 `label_configs/` 目录）：
- `image_detection.xml`
- `image_classification.xml`
- `image_segmentation.xml`
- `video_detection.xml`（使用 `<Video>` + `<VideoRectangle>` 标签，支持帧级目标跟踪标注）
- `radar_detection.xml`（雷达图像，同图像检测配置）

**Label Studio iframe 跨域配置**（docker-compose 中必须设置）：
```
LABEL_STUDIO_SESSION_COOKIE_SAMESITE=None
LABEL_STUDIO_SESSION_COOKIE_SECURE=False
LABEL_STUDIO_CORS_ALLOWED_ORIGINS=http://localhost:3000
```

### 2.5 数据增强服务（augmentation）

- 技术栈：FastAPI + Albumentations + numpy + Pillow + opencv-python
- 规则增强：Albumentations（几何变换/颜色增强/噪声/模糊等）
- GAN 增强：调用 gan-augmentor 服务（`:9104`）的 HTTP 接口
- 增强操作注册表：每个操作声明支持的模态和标注处理方式（transform/copy/none）
- 支持单样本预览和批量异步增强
- **视频增强**：逐帧处理，同一视频所有帧使用相同随机参数（`A.ReplayCompose`），保持空间一致性

### 2.6 样本集管理服务（dataset-manager）

- 技术栈：FastAPI + FiftyOne（Python 库）
- **FiftyOne 集成方式**：Python 库调用，FiftyOne App 独立暴露 `:5151` 端口，前端 iframe 直接加载，不做 FastAPI 代理
- 职责：
  - 数据集 CRUD
  - 同步管理 PostgreSQL（元数据）和 FiftyOne（可视化数据）
  - 主题标签管理（手动添加，自动识别接口预留）
  - 跨数据集筛选构建子数据集
  - 导出 COCO/YOLO/自定义格式，写 MinIO，记录版本
- **FiftyOne 数据库**：需要 MongoDB（`:27017`），通过环境变量 `FIFTYONE_DATABASE_URI=mongodb://mongodb:27017` 指定

### 2.7 训练管理服务（training-manager）

- 技术栈：FastAPI + MLflow + ONNX Runtime + onnxmltools + torch
- 训练执行：subprocess 在容器内直接运行训练脚本（不用 Docker-in-Docker）
- 推理部署：Docker Python SDK 动态启动推理容器（挂载 `/var/run/docker.sock`）
- 功能：
  - **模型构建**：从内置 model zoo 选择，配置超参数和训练策略
  - **训练**：subprocess + WebSocket 实时推送日志和指标
  - **测试**：推理评估，计算 mAP/精度/召回/F1/混淆矩阵，结果写 MLflow
  - **轻量化**：ONNX 导出 + FP16/INT8 量化 + 结构化剪枝；知识蒸馏预留接口
  - **部署**：Docker SDK 动态启动推理服务容器，路由写 PostgreSQL，gateway 读取恢复
  - **应用**：推理调用 + 可视化结果
  - **管理**：MLflow 模型注册表 + 实验对比 + 状态管理

### 2.8 ML Backend 服务群

独立 Docker 容器，实现 Label Studio ML Backend 协议（`/predict`、`/health`）：

| 服务 | 算法 | 端口 |
|---|---|---|
| image-annotator | YOLOv8n + SAHI（切片推理，适合小目标） | 9101 |
| video-annotator | YOLOv8n + ByteTrack（多目标跟踪） | 9102 |
| radar-annotator | YOLOv8n（针对时频图/RD图） | 9103 |
| gan-augmentor | CycleGAN（预训练权重，仅推理） | 9104 |

**模型权重**：打进 Docker 镜像，启动时直接加载，不依赖运行时网络。

---

## 三、数据流全貌

### 3.1 样本集构建流程

```
[上传]
 用户上传文件 → gateway
   图像：直接存 MinIO raw-data
   视频：检测格式 → 非标则 FFmpeg 转码为 H.264 mp4 → 存 MinIO raw-data
   雷达：存 MinIO raw-data → 需手动触发预处理
 写 PostgreSQL samples 表，status=uploaded(图像)/preprocessing(雷达)/ready(视频)

[雷达预处理]（雷达模态独有）
 radar-preprocess 读 MinIO 原始文件 → STFT/RD处理 → PNG 图像
 写 MinIO processed-data → 更新 samples.processed_path，status=ready

[标注]
 用户创建标注项目（annotation service → Label Studio API）
 导入样本到 LS（图像/雷达用图像 URL，视频用视频 URL）
 可选：触发自动标注（annotation service → ML Backend /predict → LS 写入预标注结果）
 用户在 iframe 中审核/修正标注
 标注完成 → LS Webhook → annotation service → 写 PostgreSQL annotations 表

[增强]（可选）
 从 PostgreSQL 读取已标注样本
 规则增强（Albumentations）或 GAN 增强（调用 gan-augmentor）
 增强样本写 MinIO augmented-data → 写 PostgreSQL augmented_samples 表
 GAN 生成样本 status=uploaded，需重新标注

[样本集管理]
 创建数据集 → 添加原始/增强样本 → 同步 FiftyOne Dataset
 用户在 FiftyOne iframe 中浏览/筛选/统计
 构建子数据集（跨数据集筛选）
 导出 COCO/YOLO 格式 → MinIO datasets bucket → 记录版本
```

### 3.2 模型训练管理流程

```
[构建] 选骨干网络 + 配置超参数 → 写 model_configs 表

[训练] 选数据集版本 → training-manager 从 MinIO 下载并解压数据集包
       subprocess 启动训练脚本 → MLflow 记录指标
       WebSocket 推送日志和指标曲线到前端
       完成 → 模型写 MinIO models bucket → MLflow 注册 → 写 model_artifacts 表

[测试] 加载模型 → 在测试集推理 → 计算指标 → 写 evaluation_results 表
       可视化结果写 MinIO inference-results

[轻量化]
  ONNX 导出（pytorch → onnx_fp32）
  量化：FP16 量化 / INT8 动态量化（onnxmltools/onnxruntime）
  剪枝：torch.nn.utils.prune 非结构化剪枝（L1 幅度剪枝）→ 重新导出 ONNX
  蒸馏：预留接口，暂不实现
  对比展示：模型大小 / 推理延迟 / 精度变化

[部署] Docker SDK 启动推理容器（挂载模型文件）
       写 deployment_instances 表（路由持久化）
       gateway 内存路由表更新

[应用] 上传样本 → 推理服务返回检测结果 + 可视化图

[管理] MLflow 模型注册表，版本/状态/实验对比
```

---

## 四、MinIO Bucket 规划

| Bucket | 用途 |
|---|---|
| `raw-data` | 原始上传文件（图像/视频/雷达） |
| `processed-data` | 雷达预处理生成的时频图/RD图 |
| `augmented-data` | 增强生成的样本 |
| `datasets` | 导出的数据集包（COCO/YOLO zip） |
| `models` | 模型文件（.pt/.onnx） |
| `inference-results` | 推理/评估可视化结果图，含 `preview/` 临时预览子目录 |

---

## 五、关键技术决策说明

### 5.1 视频标注不拆帧
Label Studio 原生支持视频帧级标注（`<VideoRectangle>` 标签），支持关键帧插值、多帧操作、自动标注结果直接展示在播放器上。视频文件以 URL 形式导入 LS，不预先拆帧，无需 video_frames 表。

### 5.2 非标准视频格式处理
在 gateway 上传接口中集成 FFmpeg，检测到非标准视频格式时自动转码为 H.264 mp4，转码结果存 MinIO，原始文件不保留（演示阶段）。FFmpeg 安装在 gateway Docker 镜像中。

### 5.3 FiftyOne 直接暴露端口
FiftyOne App 直接暴露 `:5151`，前端 iframe 加载，不做 FastAPI 代理。演示阶段够用，避免代理层的复杂度。

### 5.4 Label Studio iframe 跨域
LS 默认设置 `X-Frame-Options: SAMEORIGIN`。通过设置 `LABEL_STUDIO_SESSION_COOKIE_SAMESITE=None` 等三个环境变量解决，详见 data-flow.md。

### 5.5 训练用 subprocess 不用 Docker-in-Docker
训练脚本作为 Python 模块内置在 training-manager 镜像中，通过 subprocess 直接执行，避免 Docker-in-Docker 的路径挂载复杂度。推理服务部署才用 Docker SDK。

### 5.6 GPU 配置分离
基础 docker-compose.yml 不含 GPU 配置，GPU 配置写在 docker-compose.gpu.yml，Linux/AutoDL 部署时叠加使用，Windows 开发时不需要修改基础配置。

### 5.7 gateway 路由表持久化
推理服务部署时路由信息写 PostgreSQL，gateway 重启时从数据库恢复，避免已部署服务失效。

### 5.8 ML Backend 权重打进镜像
避免容器启动时依赖网络下载权重，提升部署稳定性。权重文件在构建镜像时通过 `COPY` 指令加入。
