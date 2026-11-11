"""Schemas for unified file & document storage endpoints (UUIDv7 IDs)."""

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    id: str  # UUIDv7 string
    filename: str
    file_type: str = "document"  # document | image | code | spreadsheet | presentation
    mime_type: str = "application/octet-stream"
    extension: str = ""
    file_size: int = 0
    minio_key: str
    thumbnail_key: Optional[str] = None
    thumbnail_url: Optional[str] = None
    content_url: Optional[str] = None
    status: str  # pending | processing | indexed | deleting | deleted | failed
    chunk_count: Optional[int] = 0
    entity_count: Optional[int] = 0
    relationship_count: Optional[int] = 0
    width: Optional[int] = None
    height: Optional[int] = None
    caption: Optional[str] = None
    ocr_text: Optional[str] = None
    extracted_metadata: Dict[str, Any] = Field(default_factory=dict)
    scope_type: str = "global"
    thread_id: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None


FileResponse = DocumentResponse


class DocumentUploadResponse(BaseModel):
    status: str
    message: str
    document: DocumentResponse


class DocumentDeleteResponse(BaseModel):
    status: str
    message: str
