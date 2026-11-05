"""Pydantic request/response schemas for User Memories and Daily Tasks."""

from typing import Optional
from pydantic import BaseModel, Field


class CreateMemoryRequest(BaseModel):
    content: str = Field(..., description="Memory content to persist")
    category: str = Field(default="fact", description="preference | fact | project | contact | note")
    importance: int = Field(default=3, ge=1, le=5)


class CreateOrUpdateTaskRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = Field(default="todo", description="todo | in_progress | done")
    priority: str = Field(default="medium", description="low | medium | high")
    due_date: Optional[str] = None
