import uuid
from sqlalchemy import Column, String, DateTime, func
from sqlalchemy.dialects.postgresql import UUID

from database import Base


class UploadedFile(Base):
    __tablename__ = "uploaded_file"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    image_id = Column(String, unique=True, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    file_name = Column(String, nullable=True)
    type = Column(String, nullable=False, default="image")
    s3_path = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
