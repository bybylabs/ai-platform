from sqlalchemy import Column, String, Integer, BigInteger, Boolean, Text, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func, text
from database import Base


class Sample(Base):
    __tablename__ = "samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    modality = Column(String(16), nullable=False)
    raw_path = Column(String(512), nullable=False)
    processed_path = Column(String(512))
    status = Column(String(32), nullable=False, default="uploaded")
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class LabelStudioProject(Base):
    __tablename__ = "label_studio_projects"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    dataset_id = Column(UUID(as_uuid=True))
    ls_project_id = Column(Integer, unique=True, nullable=False)
    ls_project_name = Column(String(255))
    modality = Column(String(16), nullable=False)
    task_type = Column(String(32), nullable=False)
    label_config = Column(Text)
    classes = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Annotation(Base):
    __tablename__ = "annotations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    sample_id = Column(UUID(as_uuid=True), nullable=False)
    label_studio_task_id = Column(Integer)
    label_studio_annotation_id = Column(Integer)
    annotator = Column(String(128))
    annotation_type = Column(String(16), nullable=False, default="manual")
    content = Column(JSONB, nullable=False)
    labels_summary = Column(JSONB)
    is_reviewed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
