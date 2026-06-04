"""
SQLAlchemy ORM 模型。
枚举字段使用 String(32)，由 PostgreSQL ENUM 类型约束。
"""
from sqlalchemy import Column, String, Integer, BigInteger, Boolean, DateTime, Text, Float, UniqueConstraint, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func, text
from database import Base


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    name = Column(String(255), unique=True, nullable=False)
    description = Column(Text)
    modality = Column(String(32), nullable=False)
    task_type = Column(String(32), nullable=False)
    fiftyone_dataset_name = Column(String(255), unique=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class DatasetSample(Base):
    __tablename__ = "dataset_samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    dataset_id = Column(UUID(as_uuid=True), nullable=False)
    sample_id = Column(UUID(as_uuid=True))
    augmented_sample_id = Column(UUID(as_uuid=True))
    split = Column(String(16))


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    dataset_id = Column(UUID(as_uuid=True), nullable=False)
    version = Column(String(64), nullable=False)
    export_format = Column(String(32), nullable=False)
    export_path = Column(String(512))
    export_status = Column(String(32), nullable=False, default="exporting")
    sample_count = Column(Integer)
    class_distribution = Column(JSONB)
    split_distribution = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Sample(Base):
    """只读，写入由 gateway 负责。"""
    __tablename__ = "samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    name = Column(String(255), nullable=False)
    modality = Column(String(16), nullable=False)
    raw_path = Column(String(512), nullable=False)
    processed_path = Column(String(512))
    width = Column(Integer)
    height = Column(Integer)
    duration_ms = Column(Integer)
    status = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class Annotation(Base):
    """只读，写入由 annotation 服务负责。"""
    __tablename__ = "annotations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    sample_id = Column(UUID(as_uuid=True), nullable=False)
    annotation_type = Column(String(16), nullable=False)
    content = Column(JSONB, nullable=False)
    labels_summary = Column(JSONB)
    is_reviewed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class AugmentedSample(Base):
    """只读，写入由 augmentation 服务负责。"""
    __tablename__ = "augmented_samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    source_sample_id = Column(UUID(as_uuid=True), nullable=False)
    augmented_path = Column(String(512), nullable=False)
    augmentation_pipeline = Column(JSONB, nullable=False)
    augmentation_type = Column(String(16), nullable=False)
    annotation_id = Column(UUID(as_uuid=True))
    annotation_transform = Column(JSONB)
    status = Column(String(32), nullable=False, default="ready")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SampleTag(Base):
    """只读，写入由 gateway 负责。"""
    __tablename__ = "sample_tags"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    sample_id = Column(UUID(as_uuid=True), nullable=False)
    tag = Column(String(128), nullable=False)
    tag_source = Column(String(32), nullable=False, default="manual")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
