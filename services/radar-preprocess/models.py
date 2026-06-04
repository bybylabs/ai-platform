from sqlalchemy import Column, String, Integer, BigInteger, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func, text
from database import Base


class Sample(Base):
    __tablename__ = "samples"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"))
    name = Column(String(255), nullable=False)
    modality = Column(String(16), nullable=False)
    raw_path = Column(String(512), nullable=False)
    processed_path = Column(String(512))
    file_size = Column(BigInteger)
    width = Column(Integer)
    height = Column(Integer)
    radar_meta = Column(JSONB)
    status = Column(String(32), nullable=False, default="uploaded")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
