"""User Connected Accounts ORM Model for Composio and OAuth Personal Services."""

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base
from app.utils.uuid7 import uuid7_str


class UserConnectedAccount(Base):
    """Postgres model representing user-connected 3rd-party accounts (UUIDv7 PK)."""

    __tablename__ = "user_connected_accounts"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    app_name = Column(String(64), nullable=False, index=True)  # e.g. "gmail", "googlecalendar", "outlook"
    connection_id = Column(String(128), nullable=True, index=True)  # Composio connection ID
    account_identifier = Column(String(255), nullable=True)  # e.g. user email address
    status = Column(String(32), nullable=False, default="ACTIVE")  # "ACTIVE", "EXPIRED", "REVOKED"
    metadata_json = Column(JSONB, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
