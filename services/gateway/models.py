"""
SQLAlchemy ORM 模型。
枚举字段使用 String(32)，由 PostgreSQL ENUM 类型约束，避免 SQLAlchemy 重复建类型。
"""
from sqlalchemy import Column, String, Integer, BigInteger, Float, Boolean, Text, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func, text
from database import Base


class Sample(Base):
    __tablename__ = "samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    name = Column(String(255), nullable=False)
    modality = Column(String(16), nullable=False)           # image / video / radar
    raw_path = Column(String(512), nullable=False)
    processed_path = Column(String(512))
    file_size = Column(BigInteger)
    width = Column(Integer)
    height = Column(Integer)
    duration_ms = Column(Integer)
    radar_meta = Column(JSONB)
    status = Column(String(32), nullable=False, default="uploaded")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class SampleTag(Base):
    __tablename__ = "sample_tags"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    sample_id = Column(UUID(as_uuid=True), nullable=False)
    tag = Column(String(128), nullable=False)
    tag_source = Column(String(32), nullable=False, default="manual")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Annotation(Base):
    """Gateway 只读此表，写入由 annotation 服务负责。"""
    __tablename__ = "annotations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    sample_id = Column(UUID(as_uuid=True), nullable=False)
    annotator = Column(String(128))
    annotation_type = Column(String(16), nullable=False)    # manual / auto
    content = Column(JSONB, nullable=False)
    labels_summary = Column(JSONB)
    is_reviewed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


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
