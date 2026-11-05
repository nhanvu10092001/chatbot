"""Pydantic request/response schemas for API endpoints."""

from app.schemas.admin import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    CreateApiKeyRequest,
    UpdateApiKeyRequest,
    UpdateModelConfigRequest,
    UpdateUpstreamSettingsRequest,
)
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from app.schemas.chat import ChatStreamRequest, Message
from app.schemas.config import (
    ConfigStatusResponse,
    ModelInfo,
    ModelListResponse,
    VerifyKeyRequest,
)
from app.schemas.document import (
    DocumentDeleteResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.schemas.memory import CreateMemoryRequest, CreateOrUpdateTaskRequest
from app.schemas.workspace import (
    CreateOrUpdateProjectRequest,
    CreateSkillRequest,
    EnhancePromptRequest,
    GenerateTitleRequest,
    UpsertChatThreadRequest,
)

__all__ = [
    "RegisterRequest",
    "LoginRequest",
    "RefreshTokenRequest",
    "ChangePasswordRequest",
    "AdminCreateUserRequest",
    "AdminUpdateUserRequest",
    "CreateApiKeyRequest",
    "UpdateApiKeyRequest",
    "UpdateModelConfigRequest",
    "UpdateUpstreamSettingsRequest",
    "CreateSkillRequest",
    "CreateOrUpdateProjectRequest",
    "UpsertChatThreadRequest",
    "GenerateTitleRequest",
    "EnhancePromptRequest",
    "CreateMemoryRequest",
    "CreateOrUpdateTaskRequest",
    "DocumentResponse",
    "DocumentUploadResponse",
    "DocumentDeleteResponse",
    "Message",
    "ChatStreamRequest",
    "ConfigStatusResponse",
    "VerifyKeyRequest",
    "ModelInfo",
    "ModelListResponse",
]
