"""Unified File Storage & Semantic Query Cache ORM definitions."""

from datetime import datetime, timezone
from sqlalchemy import BigInteger, Column, DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base
from app.utils.uuid7 import uuid7_str


class StorageFile(Base):
    """Unified Postgres model representing uploaded files (documents, images, code, spreadsheets, presentations) with UUIDv7 PK."""

    __tablename__ = "files"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    filename = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False, default="document", index=True)
    mime_type = Column(String(120), nullable=False, default="application/octet-stream")
    extension = Column(String(20), nullable=False, default="")
    file_size = Column(BigInteger, nullable=False, default=0)
    minio_key = Column(String(500), unique=True, nullable=False)
    thumbnail_key = Column(String(500), nullable=True)
    status = Column(String(20), default="queued", index=True)
    chunk_count = Column(Integer, default=0)

    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    caption = Column(Text, nullable=True)
    ocr_text = Column(Text, nullable=True)
    extracted_metadata = Column(JSONB, default=dict)

    scope_type = Column(String(20), nullable=False, default="global", index=True)
    thread_id = Column(String(36), nullable=True, index=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    @property
    def entity_count(self) -> int:
        """Alias for chunk_count."""
        return self.chunk_count or 0

    @entity_count.setter
    def entity_count(self, value: int) -> None:
        self.chunk_count = value


Document = StorageFile


class SemanticQueryCache(Base):
    """Postgres model representing cached query embeddings, citations, and responses."""

    __tablename__ = "semantic_query_cache"

    id = Column(Integer, primary_key=True, index=True)
    query = Column(String, nullable=False)
    embedding_json = Column(String, nullable=False)
    response = Column(String, nullable=False)
    citations_json = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
