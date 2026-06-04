"""
SQLAlchemy ORM 模型。
枚举字段使用 String(32)，由 PostgreSQL ENUM 类型约束，避免 SQLAlchemy 重复建类型。
"""
from sqlalchemy import Column, String, Integer, BigInteger, Boolean, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func, text
from database import Base


class Sample(Base):
    """增强服务只读此表，写入由 gateway 负责。"""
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
    """增强服务只读此表，写入由 annotation 服务负责。"""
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
    __tablename__ = "augmented_samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    source_sample_id = Column(UUID(as_uuid=True), nullable=False)
    augmented_path = Column(String(512), nullable=False)
    augmentation_pipeline = Column(JSONB, nullable=False)
    augmentation_type = Column(String(16), nullable=False)      # rule_based | gan
    model_name = Column(String(128))                             # GAN 模型名
    annotation_id = Column(UUID(as_uuid=True))                  # GAN 增强为 null
    annotation_transform = Column(JSONB)                         # 几何变换参数记录
    status = Column(String(32), nullable=False, default="ready")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class DatasetSample(Base):
    """增强服务读取数据集-样本关联关系。"""
    __tablename__ = "dataset_samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    dataset_id = Column(UUID(as_uuid=True), nullable=False)
    sample_id = Column(UUID(as_uuid=True))
    augmented_sample_id = Column(UUID(as_uuid=True))
    split = Column(String(16))
