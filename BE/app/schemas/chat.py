"""Schemas for chat endpoints."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class Message(BaseModel):
    role: str
    content: str
    attachments: Optional[List[Dict[str, Any]]] = None
    selected_file_ids: Optional[List[str]] = None
    error: Optional[bool] = None
    errorMessage: Optional[str] = None
    error_message: Optional[str] = None
    status: Optional[str] = None

    class Config:
        extra = "ignore"


class ChatStreamRequest(BaseModel):
    messages: List[Message]
    model: Optional[str] = None
    selected_file_ids: Optional[List[str]] = None
    thread_id: Optional[str] = None
