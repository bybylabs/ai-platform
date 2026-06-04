-- AI 数据与训练管理平台 — PostgreSQL 初始化脚本
-- 对应文档：docs/database-design.md
-- 注意：MLflow 使用独立数据库 mlflow，由 MLflow 自身负责建表

-- ── 创建 MLflow 数据库 ─────────────────────────────────────────────────────
CREATE DATABASE mlflow;

-- ── 切换到平台主库（ai_platform 由 POSTGRES_DB 环境变量创建，init.sql 在其中执行）

-- ── 启用 UUID 扩展 ────────────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── 枚举类型定义 ──────────────────────────────────────────────────────────

CREATE TYPE modality_enum AS ENUM ('image', 'video', 'radar');

CREATE TYPE sample_status_enum AS ENUM (
    'uploaded',       -- 已上传，等待处理
    'preprocessing',  -- 预处理中（雷达数据/非标准视频转码）
    'ready',          -- 可进入标注流程
    'annotating',     -- 已导入标注工具，标注进行中
    'annotated',      -- 标注完成
    'augmented'       -- 已有对应增强样本（不影响原样本状态）
);

CREATE TYPE annotation_type_enum AS ENUM ('manual', 'auto');

CREATE TYPE augmentation_type_enum AS ENUM ('rule_based', 'gan');

CREATE TYPE task_type_enum AS ENUM ('classification', 'detection', 'segmentation');

CREATE TYPE export_format_enum AS ENUM ('coco', 'yolo', 'custom');

CREATE TYPE job_status_enum AS ENUM ('pending', 'running', 'completed', 'failed', 'stopped');

CREATE TYPE artifact_type_enum AS ENUM (
    'pytorch',       -- PyTorch .pt 文件
    'onnx_fp32',     -- ONNX 全精度
    'onnx_fp16',     -- ONNX FP16 量化
    'onnx_int8',     -- ONNX INT8 量化
    'onnx_pruned'    -- ONNX 剪枝后导出
);

CREATE TYPE model_status_enum AS ENUM ('developing', 'testing', 'production', 'archived');

CREATE TYPE deploy_status_enum AS ENUM ('starting', 'running', 'stopped', 'error');

-- ── 样本与数据集相关表 ────────────────────────────────────────────────────

-- 原始样本表
CREATE TABLE samples (
    id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name             VARCHAR(255) NOT NULL,
    modality         modality_enum NOT NULL,
    raw_path         VARCHAR(512) NOT NULL,
    processed_path   VARCHAR(512),                    -- 雷达必填；视频为转码后 mp4 路径；图像为空
    file_size        BIGINT,
    width            INT,
    height           INT,
    duration_ms      INT,                             -- 视频时长毫秒，非视频为 null
    radar_meta       JSONB,                           -- 雷达元信息（采样率/脉冲参数等）
    status           sample_status_enum NOT NULL DEFAULT 'uploaded',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 标注结果表
CREATE TABLE annotations (
    id                          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    sample_id                   UUID NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    label_studio_task_id        INT,                  -- LS 内部 task id（仅内部使用）
    label_studio_annotation_id  INT,                  -- LS 内部 annotation id（仅内部使用）
    annotator                   VARCHAR(128),         -- "human" 或模型名
    annotation_type             annotation_type_enum NOT NULL,
    content                     JSONB NOT NULL,       -- Label Studio 标准 JSON 格式
    labels_summary              JSONB,                -- 标签摘要，如 {"cat": 3}，快速查询用
    is_reviewed                 BOOLEAN NOT NULL DEFAULT FALSE,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 增强样本表
CREATE TABLE augmented_samples (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source_sample_id        UUID NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    augmented_path          VARCHAR(512) NOT NULL,
    augmentation_pipeline   JSONB NOT NULL,           -- 增强操作序列（含参数）
    augmentation_type       augmentation_type_enum NOT NULL,
    model_name              VARCHAR(128),             -- GAN 模型名；rule_based 为 null
    annotation_id           UUID REFERENCES annotations(id) ON DELETE SET NULL,
    annotation_transform    JSONB,                    -- 几何变换参数，几何增强时填写
    status                  sample_status_enum NOT NULL DEFAULT 'uploaded',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 数据集表
CREATE TABLE datasets (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name                    VARCHAR(255) NOT NULL UNIQUE,
    description             TEXT,
    modality                VARCHAR(32),              -- image/video/radar/mixed
    task_type               task_type_enum NOT NULL,
    fiftyone_dataset_name   VARCHAR(255) UNIQUE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 数据集-样本关联表
CREATE TABLE dataset_samples (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    dataset_id              UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    sample_id               UUID REFERENCES samples(id) ON DELETE CASCADE,
    augmented_sample_id     UUID REFERENCES augmented_samples(id) ON DELETE CASCADE,
    split                   VARCHAR(16),              -- train / val / test
    CONSTRAINT chk_one_sample CHECK (
        (sample_id IS NOT NULL) != (augmented_sample_id IS NOT NULL)
    ),
    CONSTRAINT uq_dataset_sample UNIQUE (dataset_id, sample_id),
    CONSTRAINT uq_dataset_augmented UNIQUE (dataset_id, augmented_sample_id)
);

-- 数据集版本表
CREATE TABLE dataset_versions (
    id                   UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    dataset_id           UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    version              VARCHAR(64) NOT NULL,
    export_format        export_format_enum NOT NULL,
    export_path          VARCHAR(512),
    export_status        VARCHAR(32) NOT NULL DEFAULT 'exporting', -- exporting / completed / failed
    sample_count         INT,
    class_distribution   JSONB,
    split_distribution   JSONB,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Label Studio 项目映射表
CREATE TABLE label_studio_projects (
    id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    dataset_id       UUID REFERENCES datasets(id) ON DELETE SET NULL,
    ls_project_id    INT UNIQUE NOT NULL,             -- Label Studio 内部项目 ID
    ls_project_name  VARCHAR(255),
    modality         modality_enum NOT NULL,
    task_type        task_type_enum NOT NULL,
    label_config     TEXT,                            -- Label Studio XML 标签配置
    classes          JSONB,                           -- 标注类别列表，如 ["cat", "dog"]
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 样本主题标签表
CREATE TABLE sample_tags (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    sample_id   UUID NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    tag         VARCHAR(128) NOT NULL,
    tag_source  VARCHAR(32) NOT NULL DEFAULT 'manual', -- manual / auto
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_sample_tag UNIQUE (sample_id, tag)
);

-- ── 模型训练管理相关表 ────────────────────────────────────────────────────

-- 模型构建配置表
CREATE TABLE model_configs (
    id                 UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name               VARCHAR(255) NOT NULL,
    backbone           VARCHAR(128) NOT NULL,
    task_type          task_type_enum NOT NULL,
    num_classes        INT NOT NULL,
    input_size         VARCHAR(32),                   -- 如 "640x640"
    hyperparams        JSONB,                         -- epochs/lr/batch_size/optimizer 等
    training_strategy  JSONB,                         -- warmup/scheduler/early_stopping 等
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 训练任务表
CREATE TABLE training_jobs (
    id                   UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    model_config_id      UUID NOT NULL REFERENCES model_configs(id),
    dataset_version_id   UUID NOT NULL REFERENCES dataset_versions(id),
    mlflow_run_id        VARCHAR(255),
    mlflow_experiment_id VARCHAR(255),
    status               job_status_enum NOT NULL DEFAULT 'pending',
    process_pid          INT,                         -- 训练子进程 PID
    log_path             VARCHAR(512),
    best_metric          JSONB,                       -- 最佳指标快照
    started_at           TIMESTAMPTZ,
    finished_at          TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 模型产物表
CREATE TABLE model_artifacts (
    id                    UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    training_job_id       UUID NOT NULL REFERENCES training_jobs(id),
    name                  VARCHAR(255) NOT NULL,
    version               VARCHAR(64),
    artifact_type         artifact_type_enum NOT NULL,
    model_path            VARCHAR(512) NOT NULL,
    mlflow_model_version  VARCHAR(64),
    file_size_mb          FLOAT,
    inference_latency_ms  FLOAT,
    eval_metrics          JSONB,
    status                model_status_enum NOT NULL DEFAULT 'developing',
    parent_artifact_id    UUID REFERENCES model_artifacts(id) ON DELETE SET NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 评估结果表
CREATE TABLE evaluation_results (
    id                   UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    model_artifact_id    UUID NOT NULL REFERENCES model_artifacts(id),
    dataset_version_id   UUID NOT NULL REFERENCES dataset_versions(id),
    mlflow_run_id        VARCHAR(255),
    metrics              JSONB,                       -- map50/map75/precision/recall/f1 等
    confusion_matrix     JSONB,                       -- 混淆矩阵（分类任务）
    per_class_metrics    JSONB,                       -- 每类指标（检测/分割任务）
    result_visualizations JSONB,                      -- MinIO 可视化结果图路径列表
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 部署实例表（gateway 启动时从此表恢复内存路由）
CREATE TABLE deployment_instances (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    model_artifact_id   UUID NOT NULL REFERENCES model_artifacts(id),
    name                VARCHAR(255) NOT NULL UNIQUE, -- 用于路由路径
    container_id        VARCHAR(128),
    endpoint_path       VARCHAR(255),                 -- 如 /api/training/infer/my-model
    status              deploy_status_enum NOT NULL DEFAULT 'starting',
    host_port           INT UNIQUE,                   -- 宿主机映射端口（18001 起递增）
    started_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 索引 ─────────────────────────────────────────────────────────────────

CREATE INDEX idx_samples_modality_status ON samples(modality, status);
CREATE INDEX idx_samples_status ON samples(status);

CREATE INDEX idx_annotations_sample_id ON annotations(sample_id);

CREATE INDEX idx_augmented_source ON augmented_samples(source_sample_id);

CREATE INDEX idx_sample_tags_tag ON sample_tags(tag);
CREATE INDEX idx_sample_tags_sample ON sample_tags(sample_id);

CREATE INDEX idx_dataset_samples_dataset ON dataset_samples(dataset_id, split);

CREATE INDEX idx_training_jobs_status ON training_jobs(status);

CREATE INDEX idx_artifacts_job_type ON model_artifacts(training_job_id, artifact_type);
CREATE INDEX idx_artifacts_parent ON model_artifacts(parent_artifact_id);
CREATE INDEX idx_artifacts_status ON model_artifacts(status);

CREATE INDEX idx_deploy_status ON deployment_instances(status);
