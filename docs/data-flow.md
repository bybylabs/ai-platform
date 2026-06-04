# 数据流设计与项目启动配置

---

## 一、端到端状态机

**Sample 状态流转**：
```
uploaded
  ├─（图像）─────────────────────────────────► ready
  ├─（视频，标准格式）────────────────────────► ready
  ├─（视频，非标格式）── preprocessing ───────► ready
  └─（雷达）────────────── preprocessing ─────► ready
                                                  │
                                             annotating
                                                  │
                                             annotated
                                                  │
                                    （可选，有增强样本后）augmented
```

**TrainingJob 状态**：`pending → running → completed / failed / stopped`

**DeploymentInstance 状态**：`starting → running → stopped / error`

**DatasetVersion 导出状态**：`exporting → completed / failed`

---

## 二、关键跨服务调用时序

### 2.1 视频上传到标注完成

```
用户上传 .avi 视频（非标格式）
  → [gateway] 检测为非标格式，调用 FFmpeg 转码为 H.264 mp4
  → 转码结果存 MinIO raw-data，写 samples 表 status=ready
  → [前端] 创建标注项目 POST /api/annotation/projects（modality=video）
  → [annotation] 调用 LS API 创建项目，使用 video_detection.xml label config
  → [前端] 导入样本 POST /api/annotation/projects/{id}/import
  → [annotation] 将视频文件的 MinIO URL 导入为 LS Task（视频以整体导入）
  → 更新 samples status=annotating
  → （可选）触发视频自动标注 → [annotation] 调用 video-annotator /predict
    → video-annotator: YOLOv8n 逐帧检测 + ByteTrack 轨迹关联
    → 返回 LS 视频标注格式（含帧时间戳和跟踪 ID）→ LS 写入预标注结果
  → 用户在 LS iframe 播放器中审核/修正标注框，支持关键帧插值
  → 用户提交标注 → LS Webhook → [annotation] 解析结果，写 annotations 表
  → 更新 samples status=annotated
```

### 2.2 GAN 增强到重新标注入库

```
用户触发 GAN 增强 POST /api/augmentation/batch（gan_generate 操作）
  → [augmentation] 调用 gan-augmentor :9104 /generate
  → gan-augmentor: CycleGAN 推理（场景迁移，如 clear→rain）
  → 生成图像写 MinIO augmented-data
  → 写 augmented_samples 表（annotation_id=null，status=uploaded）
  → 返回提示：GAN 生成样本需重新标注才能用于训练

用户将 GAN 样本导入标注项目（同普通图像标注流程）
  → 标注完成后 augmented_samples.status=annotated
  → 可加入数据集参与训练
```

### 2.3 数据集导出到训练启动

```
用户导出数据集 POST /api/datasets/{id}/export
  → [dataset-manager] 异步：从 PostgreSQL 读取 dataset_samples
    从 MinIO 拉取图像文件和 annotations 表标注数据
    按 YOLO/COCO 格式打包 zip → 上传 MinIO datasets bucket
    写 dataset_versions 表 status=completed

用户选择版本启动训练 POST /api/training/jobs
  → [training-manager] 创建 MLflow Experiment+Run
  → 从 MinIO 下载数据集 zip，解压到容器内 /tmp/datasets/{job_id}/
  → subprocess 启动训练脚本（传入解压路径、超参数、MLflow run_id）
  → 写 training_jobs 表 status=running
  → 训练脚本写 stdout + MLflow 记录 metrics
  → [前端] WebSocket 连接，实时展示日志和指标曲线
  → 训练完成：模型文件上传 MinIO models → MLflow 注册 → 写 model_artifacts
  → 更新 training_jobs status=completed
  → 清理 /tmp/datasets/{job_id}/ 临时目录
```

### 2.4 模型部署与路由持久化

```
用户部署模型 POST /api/training/deploy
  → [training-manager] 分配端口（查 deployment_instances 表最大 host_port + 1）
  → Docker SDK 启动推理容器（挂载模型文件路径，监听 :8080）
  → 写 deployment_instances 表 status=starting
  → 容器健康检查通过 → 更新 status=running
  → 通知 gateway 更新内存路由表（POST /internal/routes/register）

gateway 重启时（路由恢复）：
  → 启动时查 deployment_instances WHERE status='running'
  → 恢复内存路由表，所有已部署推理服务立即可用
```

---

## 三、docker-compose.yml

```yaml
version: '3.8'

services:
  # ── 基础设施 ─────────────────────────────────────
  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: ai_platform
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres-data:/var/lib/postgresql/data
      - ./infra/postgres/init.sql:/docker-entrypoint-initdb.d/init.sql
    ports:
      - "5432:5432"
    networks:
      - ai-platform-net
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ai_platform"]
      interval: 10s
      timeout: 5s
      retries: 5

  mongodb:
    image: mongo:6
    volumes:
      - mongodb-data:/data/db
    ports:
      - "27017:27017"
    networks:
      - ai-platform-net
    healthcheck:
      test: ["CMD", "mongosh", "--eval", "db.adminCommand('ping')"]
      interval: 10s
      timeout: 5s
      retries: 5

  minio:
    image: minio/minio:latest
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_ROOT_USER}
      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD}
    volumes:
      - minio-data:/data
    ports:
      - "9000:9000"
      - "9001:9001"
    networks:
      - ai-platform-net
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 10s
      timeout: 5s
      retries: 5

  mlflow:
    image: ghcr.io/mlflow/mlflow:latest
    command: >
      mlflow server
      --host 0.0.0.0
      --port 5000
      --backend-store-uri postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/mlflow
      --default-artifact-root s3://models/
    environment:
      MLFLOW_S3_ENDPOINT_URL: http://minio:9000
      AWS_ACCESS_KEY_ID: ${MINIO_ROOT_USER}
      AWS_SECRET_ACCESS_KEY: ${MINIO_ROOT_PASSWORD}
    ports:
      - "5000:5000"
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
    networks:
      - ai-platform-net

  # ── 标注工具 ─────────────────────────────────────
  label-studio:
    image: heartexlabs/label-studio:latest
    environment:
      LABEL_STUDIO_HOST: http://localhost:8080
      DJANGO_DB: default
      POSTGRE_NAME: label_studio
      POSTGRE_USER: ${POSTGRES_USER}
      POSTGRE_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRE_HOST: postgres
      # 解决 iframe 跨域嵌入问题（必须配置）
      LABEL_STUDIO_SESSION_COOKIE_SAMESITE: None
      LABEL_STUDIO_SESSION_COOKIE_SECURE: "false"
      LABEL_STUDIO_CORS_ALLOWED_ORIGINS: "http://localhost:3000"
    volumes:
      - label-studio-data:/label-studio/data
    ports:
      - "8080:8080"
    depends_on:
      postgres:
        condition: service_healthy
    networks:
      - ai-platform-net

  # ── ML Backend 服务群 ────────────────────────────
  image-annotator:
    build: ./services/ml-backends/image-annotator
    ports:
      - "9101:9101"
    networks:
      - ai-platform-net

  video-annotator:
    build: ./services/ml-backends/video-annotator
    ports:
      - "9102:9102"
    networks:
      - ai-platform-net

  radar-annotator:
    build: ./services/ml-backends/radar-annotator
    ports:
      - "9103:9103"
    networks:
      - ai-platform-net

  gan-augmentor:
    build: ./services/ml-backends/gan-augmentor
    ports:
      - "9104:9104"
    networks:
      - ai-platform-net

  # ── 平台服务 ─────────────────────────────────────
  gateway:
    build: ./services/gateway
    env_file: .env
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
    networks:
      - ai-platform-net

  radar-preprocess:
    build: ./services/radar-preprocess
    env_file: .env
    ports:
      - "8002:8002"
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
    networks:
      - ai-platform-net

  annotation:
    build: ./services/annotation
    env_file: .env
    ports:
      - "8001:8001"
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
      label-studio:
        condition: service_started
    networks:
      - ai-platform-net

  augmentation:
    build: ./services/augmentation
    env_file: .env
    ports:
      - "8003:8003"
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
    networks:
      - ai-platform-net

  dataset-manager:
    build: ./services/dataset-manager
    env_file: .env
    environment:
      FIFTYONE_DATABASE_URI: mongodb://mongodb:27017
    ports:
      - "8004:8004"
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
      mongodb:
        condition: service_healthy
    networks:
      - ai-platform-net

  fiftyone-app:
    build: ./services/dataset-manager
    env_file: .env
    environment:
      FIFTYONE_DATABASE_URI: mongodb://mongodb:27017
      FIFTYONE_APP_MODE: "true"
    command: python -c "import fiftyone as fo; fo.launch_app(port=5151, remote=True)"
    ports:
      - "5151:5151"
    depends_on:
      mongodb:
        condition: service_healthy
    networks:
      - ai-platform-net

  training-manager:
    build: ./services/training-manager
    env_file: .env
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - training-tmp:/tmp/datasets
    ports:
      - "8005:8005"
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
      mlflow:
        condition: service_started
    networks:
      - ai-platform-net

  frontend:
    build: ./frontend
    ports:
      - "3000:80"
    depends_on:
      - gateway
    networks:
      - ai-platform-net

networks:
  ai-platform-net:
    driver: bridge

volumes:
  postgres-data:
  mongodb-data:
  minio-data:
  label-studio-data:
  training-tmp:
```

---

## 四、docker-compose.gpu.yml（Linux/AutoDL 叠加使用）

```yaml
version: '3.8'

# 使用方式：
# docker-compose -f docker-compose.yml -f docker-compose.gpu.yml up -d

services:
  image-annotator:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

  video-annotator:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

  radar-annotator:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

  gan-augmentor:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

  training-manager:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    environment:
      CUDA_VISIBLE_DEVICES: "0"
      NVIDIA_VISIBLE_DEVICES: all
      NVIDIA_DRIVER_CAPABILITIES: compute,utility
```

---

## 五、.env.example

```env
# 复制为 .env 并填写实际值，不要提交 .env 到 git

# PostgreSQL
POSTGRES_USER=aiplatform
POSTGRES_PASSWORD=change_me_postgres
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=ai_platform

# MinIO
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=change_me_minio
MINIO_ENDPOINT=minio:9000

# MLflow
MLFLOW_TRACKING_URI=http://mlflow:5000

# Label Studio（首次启动后从 LS 管理界面获取 API Token 填入）
LABEL_STUDIO_URL=http://label-studio:8080
LABEL_STUDIO_API_TOKEN=填入实际Token

# 服务内部地址（容器间通信）
RADAR_PREPROCESS_URL=http://radar-preprocess:8002
ANNOTATION_URL=http://annotation:8001
AUGMENTATION_URL=http://augmentation:8003
DATASET_MANAGER_URL=http://dataset-manager:8004
TRAINING_MANAGER_URL=http://training-manager:8005

# ML Backend 地址
IMAGE_ANNOTATOR_URL=http://image-annotator:9101
VIDEO_ANNOTATOR_URL=http://video-annotator:9102
RADAR_ANNOTATOR_URL=http://radar-annotator:9103
GAN_AUGMENTOR_URL=http://gan-augmentor:9104

# FiftyOne
FIFTYONE_DATABASE_URI=mongodb://mongodb:27017
```

---

## 六、.gitattributes（必须存在于项目根目录）

```
* text=auto eol=lf
*.bat text eol=crlf
*.cmd text eol=crlf
*.ps1 text eol=crlf
```

---

## 七、初次启动步骤

```bash
# 1. 克隆项目
git clone <repo> && cd ai-platform

# 2. 初始化环境变量
cp .env.example .env
# 编辑 .env，修改密码等配置

# 3. 启动基础设施
docker-compose up -d postgres mongodb minio

# 4. 初始化 MinIO Bucket（首次运行）
# 访问 http://localhost:9001，用 minioadmin 登录
# 创建以下 bucket：raw-data、processed-data、augmented-data、datasets、models、inference-results

# 5. 启动 MLflow（依赖 postgres 和 minio）
docker-compose up -d mlflow

# 6. 启动 Label Studio
docker-compose up -d label-studio
# 访问 http://localhost:8080，完成初始化，创建账号
# 进入 Account & Settings → Access Token，复制 Token 填入 .env 的 LABEL_STUDIO_API_TOKEN

# 7. 重新加载含 Token 的环境变量，启动所有服务
docker-compose up -d

# Windows 本地开发（无 GPU）：
docker-compose up -d

# Linux/AutoDL 部署（有 GPU，需安装 nvidia-container-toolkit）：
docker-compose -f docker-compose.yml -f docker-compose.gpu.yml up -d

# 8. 访问平台
# 前端：   http://localhost:3000
# MLflow:  http://localhost:5000
# MinIO:   http://localhost:9001
# FiftyOne: http://localhost:5151（在样本集管理页 iframe 中加载）
```

---

## 八、AutoDL 迁移步骤

```bash
# AutoDL 实例：推荐 RTX 3090（24GB显存），Ubuntu 22.04 + CUDA 12.x + PyTorch 2.x 预置镜像
# 存储盘：至少 50GB（镜像 + 数据集 + 模型）

# 1. 安装 Docker（AutoDL 预置镜像通常已安装）
# 2. 安装 nvidia-container-toolkit
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
    sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
    sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker

# 3. 克隆代码 + 配置 .env（同本地步骤）
git clone <repo> && cd ai-platform
cp .env.example .env
# 编辑 .env

# 4. 使用 GPU 配置启动
docker-compose -f docker-compose.yml -f docker-compose.gpu.yml up -d

# 5. AutoDL 端口映射
# 在 AutoDL 控制台配置自定义端口映射：
# 3000 → 外部可访问的前端地址
# 8000 → gateway（如需外部 API 调用）
```

---

## 九、验收检查表

- [ ] .gitattributes 存在，git log 显示行尾符正确
- [ ] `docker-compose up -d` 所有容器正常启动（无报错）
- [ ] `GET /api/health` 所有服务返回 ok
- [ ] 图像上传 → status=ready，MinIO raw-data 有文件
- [ ] 视频上传（非标格式）→ FFmpeg 自动转码 → status=ready，MinIO 有 mp4
- [ ] 雷达 .npy 上传 → 触发预处理 → 时频图/RD图生成 → status=ready
- [ ] Label Studio iframe 在平台前端中正常加载（无跨域报错）
- [ ] 创建标注项目 → GET 列表可见 → LS 中可见项目
- [ ] 图像样本导入 LS → LS 中可见标注任务
- [ ] 视频样本导入 LS → LS 播放器中可见视频，可做帧级标注
- [ ] 触发图像自动标注 → LS 中可见 YOLOv8+SAHI 预标注结果
- [ ] 触发视频自动标注 → LS 中可见 ByteTrack 跟踪框
- [ ] 标注完成导出 → annotations 表有数据
- [ ] 规则增强（翻转）→ augmented_samples 有数据且 annotation_id 非空
- [ ] GAN 增强 → augmented_samples annotation_id=null，status=uploaded
- [ ] GAN 样本完成标注后 status=annotated，可加入数据集
- [ ] 创建数据集 → 添加样本 → FiftyOne iframe（:5151）正常加载数据
- [ ] 添加主题标签 → 按标签搜索返回正确结果
- [ ] 构建子数据集（按标签筛选）→ 新数据集可见
- [ ] 导出数据集（COCO/YOLO）→ datasets bucket 有 zip，可下载
- [ ] 创建模型配置 → 启动训练 → WebSocket 实时推送日志和指标曲线
- [ ] 训练完成 → MLflow 可见实验记录 → model_artifacts 有 pytorch 记录
- [ ] 模型评估 → mAP/精度/召回指标展示，可视化结果图可见
- [ ] 量化（INT8）→ model_artifacts 新增 onnx_int8，parent_artifact_id 指向源模型
- [ ] 剪枝 → model_artifacts 新增 onnx_pruned
- [ ] 蒸馏接口 → 返回"开发中"提示
- [ ] 部署 → docker ps 可见推理容器 → deployment_instances 有记录
- [ ] gateway 重启后 → 已部署推理服务路由自动恢复
- [ ] 推理应用 → 上传图片 → 返回检测框 + 可视化图
- [ ] 模型状态更新（developing→production）→ 数据库变更正确
- [ ] Linux/AutoDL 环境：`docker-compose -f docker-compose.yml -f docker-compose.gpu.yml up -d` 正常启动，GPU 被正确分配
