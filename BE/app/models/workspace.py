"""Workspace ORM models: ChatThread, CustomSkill, and ProjectWorkspace."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base
from app.utils.uuid7 import uuid7_str


class ChatThread(Base):
    """Postgres model representing a per-user persistent chat conversation thread (UUIDv7 PK)."""

    __tablename__ = "chat_threads"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    title = Column(String(300), nullable=False, default="New Chat")
    project_id = Column(String(36), nullable=True, index=True)
    is_starred = Column(Boolean, nullable=False, default=False)
    messages = Column(JSONB, default=list)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class CustomSkill(Base):
    """Postgres model representing custom user/admin created Claude Skills (UUIDv7 PK)."""

    __tablename__ = "custom_skills"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    slug = Column(String(200), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    icon = Column(String(50), nullable=False, default="sparkles")
    category = Column(String(80), nullable=False, default="custom")
    system_prompt = Column(Text, nullable=False)
    recommended_tools = Column(JSONB, default=list)
    is_enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class ProjectWorkspace(Base):
    """Postgres model representing Claude Projects with custom instructions and scoped UUIDv7 knowledge files (UUIDv7 PK)."""

    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    name = Column(String(250), nullable=False)
    description = Column(Text, nullable=True)
    color = Column(String(50), nullable=False, default="#C96442")
    icon = Column(String(50), nullable=False, default="folder")
    custom_instructions = Column(Text, nullable=True)
    file_ids = Column(JSONB, default=list)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
