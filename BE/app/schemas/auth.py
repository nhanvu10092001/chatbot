"""Pydantic request/response schemas for Zero-Trust Authentication."""

from typing import Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: Optional[str] = Field(default="", max_length=255)
    username: Optional[str] = Field(default="", max_length=100)
    password: Optional[str] = Field(default="", max_length=128)
    full_name: Optional[str] = Field(default="", max_length=200)
    remember_me: bool = Field(default=True)


class LoginRequest(BaseModel):
    identifier: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    api_key: Optional[str] = None
    remember_me: bool = Field(default=True)


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)
    revoke_other_sessions: bool = Field(default=True)


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=255)


class ResetPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=255)
    reset_code: str = Field(..., min_length=4, max_length=32)
    new_password: str = Field(..., min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=200)
    email: Optional[str] = Field(default=None, max_length=255)
    username: Optional[str] = Field(default=None, max_length=100)
    default_model: Optional[str] = Field(default=None, max_length=200)


class CreatePersonalApiKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
