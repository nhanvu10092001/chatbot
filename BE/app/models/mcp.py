"""User-Managed Model Context Protocol (MCP) Server ORM models."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base
from app.utils.uuid7 import uuid7_str


class UserMCPServer(Base):
    """Postgres model representing user-managed Model Context Protocol (MCP) servers (UUIDv7 PK)."""

    __tablename__ = "user_mcp_servers"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    transport_type = Column(String(30), nullable=False, default="sse")  # 'sse' | 'http' | 'streamable_http' | 'stdio'
    url = Column(String(1000), nullable=True)
    command = Column(String(500), nullable=True)
    args = Column(JSONB, default=list)
    env = Column(JSONB, default=dict)
    headers = Column(JSONB, default=dict)
    is_active = Column(Boolean, nullable=False, default=True)
    status = Column(String(30), nullable=False, default="disconnected")  # 'connected' | 'error' | 'disconnected'
    last_error = Column(Text, nullable=True)
    tools_cache = Column(JSONB, default=list)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
