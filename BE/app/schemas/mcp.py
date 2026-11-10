"""Pydantic schemas for User-Managed MCP Servers."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class MCPServerToolItem(BaseModel):
    name: str
    description: Optional[str] = ""
    input_schema: Optional[Dict[str, Any]] = Field(default_factory=dict)
    is_enabled: bool = True


class CreateMCPServerRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = None
    transport_type: str = Field(default="sse", pattern="^(sse|http|streamable_http|stdio)$")
    url: Optional[str] = None
    command: Optional[str] = None
    args: List[str] = Field(default_factory=list)
    env: Dict[str, str] = Field(default_factory=dict)
    headers: Dict[str, str] = Field(default_factory=dict)
    is_active: bool = True
    auto_sync: bool = True


class UpdateMCPServerRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    description: Optional[str] = None
    transport_type: Optional[str] = Field(None, pattern="^(sse|http|streamable_http|stdio)$")
    url: Optional[str] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    headers: Optional[Dict[str, str]] = None
    is_active: Optional[bool] = None


class TestMCPServerRequest(BaseModel):
    transport_type: str = Field(default="sse", pattern="^(sse|http|streamable_http|stdio)$")
    url: Optional[str] = None
    command: Optional[str] = None
    args: List[str] = Field(default_factory=list)
    headers: Dict[str, str] = Field(default_factory=dict)


class ToggleServerRequest(BaseModel):
    is_active: bool


class ToggleToolRequest(BaseModel):
    is_enabled: bool


class MCPServerResponse(BaseModel):
    id: str
    user_id: str
    name: str
    description: Optional[str] = None
    transport_type: str
    url: Optional[str] = None
    command: Optional[str] = None
    args: List[str] = Field(default_factory=list)
    headers: Dict[str, str] = Field(default_factory=dict)
    is_active: bool
    status: str
    last_error: Optional[str] = None
    tools_cache: List[Dict[str, Any]] = Field(default_factory=list)
    tools_count: int = 0
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
