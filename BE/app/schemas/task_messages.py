"""Shared message schemas for MQ task payloads and webhook callbacks."""

from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class TaskType(str, Enum):
    INDEX = "index"
    DELETE = "delete"


class DocumentStatus(str, Enum):
    QUEUED = "queued"
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    DELETING = "deleting"
    DELETED = "deleted"
    FAILED = "failed"


# --- MQ Message Payloads ---

class IndexTaskMessage(BaseModel):
    """Message produced to document.index topic (supports unified UUIDv7 file_id)."""
    task_type: TaskType = TaskType.INDEX
    doc_id: str  # UUIDv7 file_id
    file_type: str = "document"
    mime_type: str = "application/octet-stream"
    minio_key: str
    filename: str
    llm_config: Optional[Dict[str, Any]] = None
    parsing_strategy: Optional[str] = None
    attempt: int = 1
    max_retries: int = 3
    correlation_id: str = Field(
        default_factory=lambda: __import__("uuid").uuid4().hex
    )


class DeleteTaskMessage(BaseModel):
    """Message produced to document.delete topic (supports unified UUIDv7 file_id)."""
    task_type: TaskType = TaskType.DELETE
    doc_id: str  # UUIDv7 file_id
    file_type: str = "document"
    filename: str
    minio_key: str
    thumbnail_key: Optional[str] = None
    attempt: int = 1
    max_retries: int = 3
    correlation_id: str = Field(
        default_factory=lambda: __import__("uuid").uuid4().hex
    )


# --- Webhook Callback Payload ---

class WebhookTaskComplete(BaseModel):
    """Payload sent from worker → API webhook endpoint (HMAC-signed)."""
    task_type: TaskType
    doc_id: str  # UUIDv7 file_id
    status: DocumentStatus
    chunk_count: Optional[int] = None
    error: Optional[str] = None
    correlation_id: Optional[str] = None
    extras: Optional[Dict[str, Any]] = None
