"""Persistent User Memory & Personal Daily Task ORM models."""

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String, Text

from app.database import Base
from app.utils.uuid7 import uuid7_str


class UserMemory(Base):
    """Postgres model representing persistent long-term user memories, facts, preferences, and notes (UUIDv7 PK)."""

    __tablename__ = "user_memories"

    id = Column(String(36), primary_key=True, default=uuid7_str, index=True)
    user_id = Column(String(36), nullable=True, index=True)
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
    user_id = Column(String(36), nullable=True, index=True)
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
