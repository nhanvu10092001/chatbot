from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import datetime


class ChatRequest(BaseModel):
    message: str
    thread_id: Optional[str] = None


class StreamChunk(BaseModel):
    type: str  # "content", "end", "error"
    content: str
    thread_id: str
    metadata: Optional[Dict[str, Any]] = None


class CreateThreadRequest(BaseModel):
    title: Optional[str] = None


class ThreadResponse(BaseModel):
    thread_id: str
    title: Optional[str] = None
    created_at: datetime
    message_count: int


class ChatMessageHistory(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime
    metadata: Optional[Dict[str, Any]] = None
