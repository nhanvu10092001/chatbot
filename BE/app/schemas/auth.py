"""Pydantic request/response schemas for Zero-Trust Authentication."""

from typing import Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: Optional[str] = Field(default="", max_length=255)
    username: Optional[str] = Field(default="", max_length=100)
    password: Optional[str] = Field(default="", max_length=128)
    full_name: Optional[str] = Field(default="", max_length=200)


class LoginRequest(BaseModel):
    identifier: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    api_key: Optional[str] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)
