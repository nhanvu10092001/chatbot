"""Shared message schemas for MQ task payloads and webhook callbacks."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class TaskType(str, Enum):
    INDEX = "index"
    DELETE = "delete"


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    DELETING = "deleting"
    DELETED = "deleted"
    FAILED = "failed"


# --- MQ Message Payloads ---

class IndexTaskMessage(BaseModel):
    """Message produced to document.index topic."""
    task_type: TaskType = TaskType.INDEX
    doc_id: int
    minio_key: str
    filename: str
    attempt: int = 1
    max_retries: int = 3
    correlation_id: str = Field(
        default_factory=lambda: __import__("uuid").uuid4().hex
    )


class DeleteTaskMessage(BaseModel):
    """Message produced to document.delete topic."""
    task_type: TaskType = TaskType.DELETE
    doc_id: int
    filename: str
    minio_key: str
    attempt: int = 1
    max_retries: int = 3
    correlation_id: str = Field(
        default_factory=lambda: __import__("uuid").uuid4().hex
    )


# --- Webhook Callback Payload ---

class WebhookTaskComplete(BaseModel):
    """Payload sent from worker → API webhook endpoint (HMAC-signed)."""
    task_type: TaskType
    doc_id: int
    status: DocumentStatus
    chunk_count: Optional[int] = None
    error: Optional[str] = None
    correlation_id: Optional[str] = None
