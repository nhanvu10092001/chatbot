"""FastAPI router endpoints for configuration settings."""

import logging
from fastapi import APIRouter

from app.config import settings
from app.schemas.config import (
    ConfigStatusResponse,
    ModelListResponse,
    ModelInfo,
    VerifyKeyRequest,
)
from app.services.auth_service import list_all_models_sync

logger = logging.getLogger("BE.routers.config_router")

router = APIRouter()


@router.get("/api/config", response_model=ConfigStatusResponse)
async def get_config():
    # Per-user dynamic LLM architecture: system key is no longer used
    return ConfigStatusResponse(hasSystemKey=True)


@router.get("/v1/models", response_model=ModelListResponse)
@router.get("/models", response_model=ModelListResponse)
async def list_models():
    """Return enabled models directly from the system. Strict no-fallback policy."""
    models = list_all_models_sync(include_disabled=False)
    return ModelListResponse(data=[ModelInfo(id=m["id"]) for m in models])


@router.post("/api/verify-key")
async def verify_key(req: VerifyKeyRequest):
    logger.info("Verifying configuration and database connectivity...")
    try:
        settings.validate()
        return {"valid": True, "message": "Server configuration is valid and active!"}
    except Exception as e:
        logger.error(f"Validation failed: {e}")
        return {"valid": False, "message": f"Configuration error: {str(e)}"}
