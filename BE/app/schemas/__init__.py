"""Pydantic request/response schemas for API endpoints."""

from app.schemas.admin import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
)
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from app.schemas.chat import ChatStreamRequest, Message
from app.schemas.document import (
    ChunkItemResponse,
    DocumentChunkListResponse,
    DocumentDeleteResponse,
    DocumentResponse,
    DocumentUploadResponse,
    UpdateChunkRequest,
    UpdateChunkResponse,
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
]
