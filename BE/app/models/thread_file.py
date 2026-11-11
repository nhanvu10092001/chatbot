"""ORM model for thread-scoped file associations."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, String, UniqueConstraint
from app.database import Base
from app.utils.uuid7 import uuid7_str


class ThreadFile(Base):
    """Junction table linking files to chat threads with per-file activation control."""

    __tablename__ = "thread_files"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    thread_id = Column(String(36), nullable=False, index=True)
    file_id = Column(String(36), nullable=False, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    attached_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("thread_id", "file_id", name="uq_thread_file"),
    )
