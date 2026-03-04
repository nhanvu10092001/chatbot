from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from uuid import UUID
from datetime import datetime


# ==================== Request Schemas ====================
class AccountCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: Optional[str] = None


class AccountUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    is_active: Optional[bool] = None


class AccountChangePassword(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=6)


class LoginRequest(BaseModel):
    username: str
    password: str


# ==================== Response Schemas ====================
class AccountResponse(BaseModel):
    id: UUID
    username: str
    email: str
    full_name: Optional[str] = None
    is_active: bool
    is_superuser: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MessageResponse(BaseModel):
    message: str


# ==================== User Settings Schemas ====================
class UserSettingsUpdate(BaseModel):
    openai_api_key: Optional[str] = None


class UserSettingsResponse(BaseModel):
    openai_api_key_masked: Optional[str] = None
    has_openai_key: bool = False

