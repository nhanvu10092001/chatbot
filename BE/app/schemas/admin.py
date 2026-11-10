"""Pydantic request/response schemas for Enterprise Admin Console governance."""

from typing import List, Optional
from pydantic import BaseModel, Field


class AdminCreateUserRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    username: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: Optional[str] = ""
    role: str = Field(default="user", description="'user' or 'admin'")
    allowed_models: List[str] = Field(default_factory=lambda: ["*"])
    default_model: Optional[str] = "claude-sonnet-4-6"
    allowed_tools: List[str] = Field(default_factory=lambda: ["*"])
    allowed_skills: List[str] = Field(default_factory=lambda: ["*"])
    is_active: bool = True


class AdminUpdateUserRequest(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    allowed_models: Optional[List[str]] = None
    default_model: Optional[str] = None
    allowed_tools: Optional[List[str]] = None
    allowed_skills: Optional[List[str]] = None
    is_active: Optional[bool] = None
    unlock_account: Optional[bool] = None
    new_password: Optional[str] = None
