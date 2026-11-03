"""Database models representing schema definitions."""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime
from app.database import Base


class Document(Base):
    """Postgres model representing uploaded documents and their indexing metadata."""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    minio_key = Column(String, unique=True, nullable=False)
    status = Column(String, default="pending")  # pending, processing, indexed, failed
    entity_count = Column(Integer, default=0)
    relationship_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class SemanticQueryCache(Base):
    """Postgres model representing cached query embeddings, citations, and responses."""
    __tablename__ = "semantic_query_cache"

    id = Column(Integer, primary_key=True, index=True)
    query = Column(String, nullable=False)
    embedding_json = Column(String, nullable=False)
    response = Column(String, nullable=False)
    citations_json = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
