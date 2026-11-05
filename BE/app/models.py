"""Database models representing schema definitions."""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, BigInteger, Text, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from app.database import Base
from app.utils.uuid7 import uuid7_str


class StorageFile(Base):
    """Unified Postgres model representing uploaded files (documents, images, code, spreadsheets, presentations) with UUIDv7 PK."""
    __tablename__ = "files"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    filename = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False, default="document", index=True)  # document | image | code | spreadsheet | presentation
    mime_type = Column(String(120), nullable=False, default="application/octet-stream")
    extension = Column(String(20), nullable=False, default="")
    file_size = Column(BigInteger, nullable=False, default=0)
    minio_key = Column(String(500), unique=True, nullable=False)
    thumbnail_key = Column(String(500), nullable=True)
    status = Column(String(20), default="pending", index=True)  # pending, processing, indexed, failed, deleting
    chunk_count = Column(Integer, default=0)

    # Rich extracted metadata
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    caption = Column(Text, nullable=True)
    ocr_text = Column(Text, nullable=True)
    extracted_metadata = Column(JSONB, default=dict)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    @property
    def entity_count(self) -> int:
        """Backward-compatible alias for chunk_count."""
        return self.chunk_count or 0

    @entity_count.setter
    def entity_count(self, value: int) -> None:
        self.chunk_count = value


# Backward compatibility alias for existing imports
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


class UserMemory(Base):
    """Postgres model representing persistent long-term user memories, facts, preferences, and notes (UUIDv7 PK)."""
    __tablename__ = "user_memories"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    category = Column(
        String(50),
        nullable=False,
        default="fact",
        index=True,
    )  # preference | fact | project | contact | note
    content = Column(Text, nullable=False)
    importance = Column(Integer, nullable=False, default=3, index=True)  # 1 (low) to 5 (critical)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class DailyTask(Base):
    """Postgres model representing personal daily tasks, to-dos, and scheduled reminders (UUIDv7 PK)."""
    __tablename__ = "daily_tasks"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(
        String(30),
        nullable=False,
        default="todo",
        index=True,
    )  # todo | in_progress | done
    priority = Column(
        String(20),
        nullable=False,
        default="medium",
        index=True,
    )  # low | medium | high
    due_date = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class ApiKeyRecord(Base):
    """Postgres model representing user/admin API keys and per-key model/tool entitlements (UUIDv7 PK)."""
    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    name = Column(String(200), nullable=False)
    key_value = Column(String(200), unique=True, nullable=False, index=True)
    key_prefix = Column(String(30), nullable=False, default="sk-claude-")
    role = Column(String(30), nullable=False, default="user", index=True)  # "admin" | "user"
    allowed_models = Column(JSONB, default=lambda: ["*"])  # ["*"] or list of model IDs from localhost:8080
    default_model = Column(String(200), nullable=True)
    allowed_tools = Column(JSONB, default=lambda: ["*"])
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    usage_count = Column(Integer, nullable=False, default=0)
    last_used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class UpstreamModelConfig(Base):
    """Postgres model representing models discovered from upstream proxy (localhost:8080/v1/models) and admin settings."""
    __tablename__ = "upstream_models"

    id = Column(String(200), primary_key=True, index=True)
    display_name = Column(String(250), nullable=False)
    owned_by = Column(String(100), nullable=True, default="anthropic")
    description = Column(Text, nullable=True)
    provider_type = Column(String(50), nullable=False, default="claude")
    supports_thinking = Column(Boolean, nullable=False, default=False)
    supports_vision = Column(Boolean, nullable=False, default=True)
    is_enabled = Column(Boolean, nullable=False, default=True, index=True)
    sort_order = Column(Integer, nullable=False, default=100)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class CustomSkill(Base):
    """Postgres model representing custom user/admin created Claude Skills (UUIDv7 PK)."""
    __tablename__ = "custom_skills"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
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


