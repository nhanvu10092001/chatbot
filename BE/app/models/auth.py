"""Authentication, RBAC, Session, and Upstream Model ORM definitions."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database import Base
from app.utils.uuid7 import uuid7_str


class User(Base):
    """Postgres model representing an authenticated User or Administrator (UUIDv7 PK)."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    full_name = Column(String(200), nullable=True, default="")
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="user", index=True)  # "admin" | "user"
    allowed_models = Column(JSONB, default=lambda: ["*"])
    default_model = Column(String(200), nullable=True, default="claude-sonnet-4-6")
    allowed_tools = Column(JSONB, default=lambda: ["*"])
    allowed_skills = Column(JSONB, default=lambda: ["*"])
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    last_login_at = Column(DateTime, nullable=True)

    # Per-user LLM Provider & Model Settings (LangChain ecosystem)
    llm_provider = Column(String(50), nullable=True)
    llm_host = Column(String(500), nullable=True)
    llm_api_key = Column(String(500), nullable=True)
    llm_model = Column(String(200), nullable=True)
    llm_models_cache = Column(JSONB, nullable=True, default=lambda: [])
    llm_configs = Column(JSONB, nullable=True, default=lambda: {})

    user_providers = relationship("UserLLMProvider", back_populates="user", cascade="all, delete-orphan")

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class AuthSessionRecord(Base):
    """Postgres model representing rotating HttpOnly refresh token sessions with family reuse detection."""

    __tablename__ = "auth_sessions"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    token_family_id = Column(String(36), nullable=False, index=True)
    refresh_token_hash = Column(String(128), unique=True, nullable=False, index=True)
    user_agent = Column(String(500), nullable=True)
    ip_address = Column(String(64), nullable=True)
    is_revoked = Column(Boolean, nullable=False, default=False, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    rotated_at = Column(DateTime, nullable=True)


class ApiKeyRecord(Base):
    """Postgres model representing user/admin API keys and per-key model/tool entitlements (UUIDv7 PK)."""

    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    key_value = Column(String(200), unique=True, nullable=False, index=True)
    key_hash = Column(String(128), nullable=True, index=True)
    key_prefix = Column(String(30), nullable=False, default="sk-claude-")
    role = Column(String(30), nullable=False, default="user", index=True)  # "admin" | "user"
    allowed_models = Column(JSONB, default=lambda: ["*"])
    default_model = Column(String(200), nullable=True)
    allowed_tools = Column(JSONB, default=lambda: ["*"])
    allowed_skills = Column(JSONB, default=lambda: ["*"])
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
    """Postgres model representing models discovered from upstream proxy (host.docker.internal:8080/v1/models) and admin settings."""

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


class SystemTool(Base):
    """Postgres model representing system tools available to agents, stored by tool_id."""

    __tablename__ = "system_tools"

    id = Column(String(100), primary_key=True, index=True)  # e.g., 'search_web', 'search_documents'
    name = Column(String(200), nullable=False)  # Display label
    category = Column(String(80), nullable=False, default="utilities", index=True)
    category_label = Column(String(100), nullable=False, default="Utilities")
    description = Column(Text, nullable=True)
    is_enabled = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class LLMProviderConfig(Base):
    """Postgres model representing supported LLM providers in the database."""

    __tablename__ = "llm_providers"

    id = Column(String(50), primary_key=True, index=True)  # e.g., 'openai', 'anthropic', 'google_genai'
    name = Column(String(100), nullable=False)
    default_host = Column(String(255), nullable=False)
    requires_api_key = Column(Boolean, nullable=False, default=True)
    key_prefix_hint = Column(String(50), nullable=True, default="")
    description = Column(Text, nullable=True)
    icon = Column(String(50), nullable=True, default="bot")
    is_enabled = Column(Boolean, nullable=False, default=True, index=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class UserLLMProvider(Base):
    """Postgres model linking a User with a configured LLM Provider, API Key, host, and model.

    Allows a single user to configure multiple LLM providers (e.g. OpenAI, Anthropic, Ollama, Gemini),
    and select/activate one for live chat execution.
    """

    __tablename__ = "user_llm_providers"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_id = Column(String(50), ForeignKey("llm_providers.id", ondelete="CASCADE"), nullable=False, index=True)
    api_key = Column(String(500), nullable=True)
    host = Column(String(500), nullable=True)
    selected_model = Column(String(200), nullable=True)
    models_cache = Column(JSONB, nullable=True, default=lambda: [])
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("user_id", "provider_id", name="uq_user_provider"),
    )

    user = relationship("User", back_populates="user_providers")

