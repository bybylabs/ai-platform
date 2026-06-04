# 数据库与存储设计文档

---

## 一、设计原则

- PostgreSQL 只存元数据和结构化信息，文件本体全部存 MinIO
- 所有文件引用字段存 MinIO 对象路径（格式：`bucket/path/to/file.ext`）
- 演示阶段不做软删除，直接物理删除
- 表名使用小写+下划线，主键统一用 UUID
- 枚举类型用 PostgreSQL `CREATE TYPE` 定义，不用字符串
- 无视频拆帧，无 video_frames 表，视频以文件为单位管理

---

## 二、枚举类型定义

```sql
CREATE TYPE modality_enum AS ENUM ('image', 'video', 'radar');
CREATE TYPE sample_status_enum AS ENUM (
    'uploaded',      -- 已上传，等待处理
    'preprocessing', -- 雷达数据预处理中
    'ready',         -- 可进入标注流程
    'annotating',    -- 已导入 LS，标注进行中
    'annotated',     -- 标注完成
    'augmented'      -- 已有对应增强样本（不影响原样本本身状态）
);
CREATE TYPE annotation_type_enum AS ENUM ('manual', 'auto');
CREATE TYPE augmentation_type_enum AS ENUM ('rule_based', 'gan');
CREATE TYPE task_type_enum AS ENUM ('classification', 'detection', 'segmentation');
CREATE TYPE export_format_enum AS ENUM ('coco', 'yolo', 'custom');
CREATE TYPE job_status_enum AS ENUM ('pending', 'running', 'completed', 'failed', 'stopped');
CREATE TYPE artifact_type_enum AS ENUM (
    'pytorch',        -- PyTorch .pt 文件
    'onnx_fp32',      -- ONNX 全精度
    'onnx_fp16',      -- ONNX FP16 量化
    'onnx_int8',      -- ONNX INT8 量化
    'onnx_pruned'     -- ONNX 剪枝后导出
);
CREATE TYPE model_status_enum AS ENUM ('developing', 'testing', 'production', 'archived');
CREATE TYPE deploy_status_enum AS ENUM ('starting', 'running', 'stopped', 'error');
```

---

## 三、数据库表结构

### 3.1 样本与数据集相关

#### `samples` — 原始样本表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 样本唯一 ID |
| name | VARCHAR(255) | 文件原始名 |
| modality | modality_enum | 模态 |
| raw_path | VARCHAR(512) | MinIO 原始文件路径 |
| processed_path | VARCHAR(512) | 预处理后路径（雷达必填，视频为转码后 mp4 路径，图像为空） |
| file_size | BIGINT | 文件大小（字节） |
| width | INT | 宽度（图像/视频/雷达生成图） |
| height | INT | 高度 |
| duration_ms | INT | 视频时长毫秒（非视频为 null） |
| radar_meta | JSONB | 雷达元信息（采样率/脉冲参数等，雷达模态专用） |
| status | sample_status_enum | 当前状态 |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

#### `annotations` — 标注结果表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| sample_id | UUID FK→samples | 关联样本（图像/视频/雷达均指向 samples 表） |
| label_studio_task_id | INT | LS 内部 task id（仅内部使用） |
| label_studio_annotation_id | INT | LS 内部 annotation id（仅内部使用） |
| annotator | VARCHAR(128) | 标注者（"human" 或模型名） |
| annotation_type | annotation_type_enum | 标注类型 |
| content | JSONB | 标注内容（Label Studio 标准 JSON 格式） |
| labels_summary | JSONB | 标签摘要（快速查询用，如 `{"uav": 3}`） |
| is_reviewed | BOOLEAN | 自动标注是否经人工审核 |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

*注：视频标注的 content 字段中包含帧时间戳信息，Label Studio 视频标注格式原生支持帧级标注结果。*

#### `augmented_samples` — 增强样本表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| source_sample_id | UUID FK→samples | 源样本 ID |
| augmented_path | VARCHAR(512) | MinIO 增强后文件路径 |
| augmentation_pipeline | JSONB | 增强操作序列（含参数） |
| augmentation_type | augmentation_type_enum | 增强类型 |
| model_name | VARCHAR(128) | GAN 模型名（rule_based 为 null） |
| annotation_id | UUID FK→annotations | 继承的标注 ID（GAN 增强为 null，需重新标注） |
| annotation_transform | JSONB | 几何变换参数（用于记录标注坐标变换，几何增强时填写） |
| status | sample_status_enum | GAN 生成样本初始为 uploaded，重新标注后为 annotated |
| created_at | TIMESTAMPTZ | |

#### `datasets` — 数据集表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| name | VARCHAR(255) UNIQUE | 数据集名称（唯一） |
| description | TEXT | 描述 |
| modality | VARCHAR(32) | 模态（image/video/radar/mixed） |
| task_type | task_type_enum | 任务类型 |
| fiftyone_dataset_name | VARCHAR(255) UNIQUE | FiftyOne 内部数据集名 |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

#### `dataset_samples` — 数据集-样本关联表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 独立主键，避免 ORM 映射问题 |
| dataset_id | UUID FK→datasets NOT NULL | |
| sample_id | UUID FK→samples | 原始样本（与 augmented_sample_id 二选一） |
| augmented_sample_id | UUID FK→augmented_samples | 增强样本（与 sample_id 二选一） |
| split | VARCHAR(16) | train / val / test |

```sql
-- 约束
CONSTRAINT chk_one_sample CHECK (
    (sample_id IS NOT NULL) != (augmented_sample_id IS NOT NULL)
),
CONSTRAINT uq_dataset_sample UNIQUE (dataset_id, sample_id),
CONSTRAINT uq_dataset_augmented UNIQUE (dataset_id, augmented_sample_id)
```

#### `dataset_versions` — 数据集版本表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| dataset_id | UUID FK→datasets | |
| version | VARCHAR(64) | 版本号（如 v1.0） |
| export_format | export_format_enum | 导出格式 |
| export_path | VARCHAR(512) | MinIO 导出包路径 |
| export_status | VARCHAR(32) | exporting / completed / failed |
| sample_count | INT | 样本数量快照 |
| class_distribution | JSONB | 类别分布快照 |
| split_distribution | JSONB | 划分分布（如 `{"train": 400, "val": 50, "test": 50}`） |
| created_at | TIMESTAMPTZ | |

#### `label_studio_projects` — LS 项目映射表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 平台内部项目 ID（对外暴露） |
| dataset_id | UUID FK→datasets | 关联数据集 |
| ls_project_id | INT UNIQUE | Label Studio 内部项目 ID（仅内部使用） |
| ls_project_name | VARCHAR(255) | |
| modality | modality_enum | |
| task_type | task_type_enum | |
| label_config | TEXT | Label Studio XML 标签配置 |
| classes | JSONB | 标注类别列表（如 `["uav", "bird"]`） |
| created_at | TIMESTAMPTZ | |

#### `sample_tags` — 样本主题标签表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| sample_id | UUID FK→samples | |
| tag | VARCHAR(128) | 标签值（如 "sunny", "rain", "sea_background", "multi_target"） |
| tag_source | VARCHAR(32) | manual（手动）/ auto（自动识别，预留） |
| created_at | TIMESTAMPTZ | |

```sql
CONSTRAINT uq_sample_tag UNIQUE (sample_id, tag)
```

---

### 3.2 模型训练管理相关

#### `model_configs` — 模型构建配置表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| name | VARCHAR(255) | 配置名称 |
| backbone | VARCHAR(128) | 骨干网络（yolov8n/yolov8s/vit-base-patch16/resnet50 等） |
| task_type | task_type_enum | |
| num_classes | INT | 类别数 |
| input_size | VARCHAR(32) | 输入尺寸（如 "640x640"） |
| hyperparams | JSONB | 超参数（epochs/lr/batch_size/optimizer/momentum 等） |
| training_strategy | JSONB | 训练策略（warmup/scheduler/early_stopping 等） |
| created_at | TIMESTAMPTZ | |

#### `training_jobs` — 训练任务表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| model_config_id | UUID FK→model_configs | |
| dataset_version_id | UUID FK→dataset_versions | |
| mlflow_run_id | VARCHAR(255) | MLflow Run ID |
| mlflow_experiment_id | VARCHAR(255) | MLflow Experiment ID |
| status | job_status_enum | |
| process_pid | INT | 训练子进程 PID（用于停止训练） |
| log_path | VARCHAR(512) | MinIO 训练日志路径 |
| best_metric | JSONB | 最佳指标快照（map50/accuracy 等） |
| started_at | TIMESTAMPTZ | |
| finished_at | TIMESTAMPTZ | |
| created_at | TIMESTAMPTZ | |

#### `model_artifacts` — 模型产物表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| training_job_id | UUID FK→training_jobs | |
| name | VARCHAR(255) | 模型名称 |
| version | VARCHAR(64) | 版本号 |
| artifact_type | artifact_type_enum | 模型类型（含格式和量化信息） |
| model_path | VARCHAR(512) | MinIO 模型文件路径 |
| mlflow_model_version | VARCHAR(64) | MLflow 注册版本（可空） |
| file_size_mb | FLOAT | 文件大小（MB） |
| inference_latency_ms | FLOAT | 推理延迟基准（ms） |
| eval_metrics | JSONB | 最新评估指标摘要 |
| status | model_status_enum | 生命周期状态 |
| parent_artifact_id | UUID FK→model_artifacts | 量化/剪枝来源模型（可空） |
| created_at | TIMESTAMPTZ | |

#### `evaluation_results` — 评估结果表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| model_artifact_id | UUID FK→model_artifacts | |
| dataset_version_id | UUID FK→dataset_versions | 测试集版本 |
| mlflow_run_id | VARCHAR(255) | |
| metrics | JSONB | 完整评估指标（map50/map75/precision/recall/f1 等） |
| confusion_matrix | JSONB | 混淆矩阵（分类任务） |
| per_class_metrics | JSONB | 每类指标（检测/分割任务） |
| result_visualizations | JSONB | MinIO 可视化结果图路径列表 |
| created_at | TIMESTAMPTZ | |

#### `deployment_instances` — 部署实例表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | |
| model_artifact_id | UUID FK→model_artifacts | |
| name | VARCHAR(255) UNIQUE | 实例名（用于路由路径） |
| container_id | VARCHAR(128) | Docker 容器 ID |
| endpoint_path | VARCHAR(255) | 推理路径（如 /api/training/infer/my-model） |
| status | deploy_status_enum | |
| host_port | INT UNIQUE | 宿主机映射端口（18001 起递增） |
| started_at | TIMESTAMPTZ | |
| created_at | TIMESTAMPTZ | |

*gateway 启动时从此表读取 status=running 的记录，恢复内存路由表。*

---

## 四、MinIO 对象路径规范

路径格式：`{bucket}/{year}/{month}/{uuid_prefix}.{ext}`

```
raw-data/2025/01/a1b2c3d4.jpg                        # 图像原始
raw-data/2025/01/a1b2c3d4.mp4                        # 视频（转码后标准 mp4）
raw-data/2025/01/a1b2c3d4.npy                        # 雷达原始
processed-data/2025/01/a1b2c3d4_spectrogram.png      # 雷达时频图
processed-data/2025/01/a1b2c3d4_range_doppler.png    # 雷达 RD 图
augmented-data/2025/01/a1b2c3d4_aug_001.jpg          # 增强样本
datasets/2025/01/b2c3d4e5_v1.0_yolo.zip             # 数据集包
models/2025/01/c3d4e5f6_yolov8n.pt                  # PyTorch 模型
models/2025/01/c3d4e5f6_yolov8n_fp32.onnx           # ONNX 全精度
models/2025/01/c3d4e5f6_yolov8n_int8.onnx           # INT8 量化
inference-results/2025/01/d4e5f6a7_result.jpg        # 推理可视化
inference-results/preview/e5f6a7b8_preview.jpg       # 临时预览图
```

---

## 五、关键索引

```sql
-- samples
CREATE INDEX idx_samples_modality_status ON samples(modality, status);
CREATE INDEX idx_samples_status ON samples(status);

-- annotations
CREATE INDEX idx_annotations_sample_id ON annotations(sample_id);

-- augmented_samples
CREATE INDEX idx_augmented_source ON augmented_samples(source_sample_id);

-- sample_tags
CREATE INDEX idx_sample_tags_tag ON sample_tags(tag);
CREATE INDEX idx_sample_tags_sample ON sample_tags(sample_id);

-- dataset_samples
CREATE INDEX idx_dataset_samples_dataset ON dataset_samples(dataset_id, split);

-- training_jobs
CREATE INDEX idx_training_jobs_status ON training_jobs(status);

-- model_artifacts
CREATE INDEX idx_artifacts_job_type ON model_artifacts(training_job_id, artifact_type);
CREATE INDEX idx_artifacts_parent ON model_artifacts(parent_artifact_id);
CREATE INDEX idx_artifacts_status ON model_artifacts(status);

-- deployment_instances
CREATE INDEX idx_deploy_status ON deployment_instances(status);
```
