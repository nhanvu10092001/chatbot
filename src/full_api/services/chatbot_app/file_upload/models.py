import uuid
from sqlalchemy import Column, String, Integer, DateTime
from sqlalchemy.sql import func

from database import Base


class ChatUploadedFile(Base):
    __tablename__ = "chat_uploaded_files"

    id = Column(Integer, primary_key=True, autoincrement=True)
    file_id = Column(String, unique=True, nullable=False, index=True)
    user_id = Column(String(64), nullable=False, index=True)
    file_name = Column(String, nullable=True)
    file_type = Column(String, nullable=False)
    s3_path = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

