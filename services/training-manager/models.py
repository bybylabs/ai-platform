"""SQLAlchemy ORM 模型（枚举字段均用 String(32)，由 PostgreSQL ENUM 约束）。"""
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func, text
from database import Base


class ModelConfig(Base):
    __tablename__ = "model_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    name = Column(String(255), nullable=False)
    backbone = Column(String(128), nullable=False)
    task_type = Column(String(32), nullable=False)
    num_classes = Column(Integer, nullable=False)
    input_size = Column(String(32), nullable=False, default="640x640")
    hyperparams = Column(JSONB, nullable=False)
    training_strategy = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class DatasetVersion(Base):
    """只读，写入由 dataset-manager 负责。"""
    __tablename__ = "dataset_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    dataset_id = Column(UUID(as_uuid=True), nullable=False)
    version = Column(String(64), nullable=False)
    export_format = Column(String(32), nullable=False)
    export_path = Column(String(512))
    export_status = Column(String(32), nullable=False)
    sample_count = Column(Integer)
    class_distribution = Column(JSONB)
    split_distribution = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TrainingJob(Base):
    __tablename__ = "training_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    model_config_id = Column(UUID(as_uuid=True), nullable=False)
    dataset_version_id = Column(UUID(as_uuid=True), nullable=False)
    mlflow_run_id = Column(String(255))
    mlflow_experiment_id = Column(String(255))
    status = Column(String(32), nullable=False, default="pending")
    process_pid = Column(Integer)
    log_path = Column(String(512))
    best_metric = Column(JSONB)
    started_at = Column(DateTime(timezone=True))
    finished_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ModelArtifact(Base):
    __tablename__ = "model_artifacts"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    training_job_id = Column(UUID(as_uuid=True), nullable=False)
    name = Column(String(255), nullable=False)
    version = Column(String(64), nullable=False, default="v1")
    artifact_type = Column(String(32), nullable=False)   # pytorch|onnx_fp32|onnx_fp16|onnx_int8|onnx_pruned
    model_path = Column(String(512), nullable=False)
    mlflow_model_version = Column(String(64))
    file_size_mb = Column(Float)
    inference_latency_ms = Column(Float)
    eval_metrics = Column(JSONB)
    status = Column(String(32), nullable=False, default="developing")
    parent_artifact_id = Column(UUID(as_uuid=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    model_artifact_id = Column(UUID(as_uuid=True), nullable=False)
    dataset_version_id = Column(UUID(as_uuid=True), nullable=False)
    mlflow_run_id = Column(String(255))
    metrics = Column(JSONB)
    confusion_matrix = Column(JSONB)
    per_class_metrics = Column(JSONB)
    result_visualizations = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class DeploymentInstance(Base):
    __tablename__ = "deployment_instances"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    model_artifact_id = Column(UUID(as_uuid=True), nullable=False)
    name = Column(String(255), unique=True, nullable=False)
    container_id = Column(String(128))
    endpoint_path = Column(String(255))
    status = Column(String(16), nullable=False, default="starting")
    host_port = Column(Integer, unique=True)
    started_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
