"""Pydantic request/response schemas for Claude Skills, Projects, Chat Threads, and AI Utilities."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CreateSkillRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = None
    description: Optional[str] = ""
    icon: str = "sparkles"
    category: str = "custom"
    system_prompt: str = Field(..., min_length=5)
    recommended_tools: List[str] = Field(default_factory=list)


class CreateOrUpdateProjectRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = "#C96442"
    icon: Optional[str] = "folder"
    custom_instructions: Optional[str] = None
    instructions: Optional[str] = None
    file_ids: Optional[List[str]] = None


class UpsertChatThreadRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=300)
    project_id: Optional[str] = None
    is_starred: bool = False
    starred: Optional[bool] = None
    messages: List[Dict[str, Any]] = Field(default_factory=list)


class GenerateTitleRequest(BaseModel):
    messages: List[Dict[str, Any]]
    model_id: Optional[str] = None


class EnhancePromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    model_id: Optional[str] = None
