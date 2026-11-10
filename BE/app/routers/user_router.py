"""FastAPI router for per-user LLM provider, host, model, and API key management."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import get_current_user
from app.services.llm_provider_service import (
    SUPPORTED_PROVIDERS,
    clear_user_llm_config,
    delete_user_llm_provider,
    fetch_provider_models,
    get_supported_providers_list,
    get_user_all_provider_configs,
    get_user_llm_config,
    mask_api_key,
    save_user_llm_config,
    set_active_provider,
)

logger = logging.getLogger("BE.routers.user_router")

router = APIRouter(prefix="/api/user", tags=["user"])


class FetchModelsRequest(BaseModel):
    provider: str = Field(..., description="Provider identifier (e.g. openai, google_genai, ollama, anthropic)")
    host: Optional[str] = Field(None, description="Custom host endpoint or base URL")
    api_key: Optional[str] = Field(None, description="Provider API key")


class SaveLLMSettingsRequest(BaseModel):
    provider: str = Field(..., description="Provider identifier")
    host: Optional[str] = Field(None, description="Host endpoint URL")
    api_key: Optional[str] = Field(None, description="Provider API key")
    model: str = Field(..., description="Selected model from fetched models list")
    models_cache: Optional[List[Dict[str, Any]]] = Field(None, description="List of fetched models to cache")
    is_active: bool = Field(True, description="Whether to set this provider as the active provider")


class ActivateProviderRequest(BaseModel):
    provider: str = Field(..., description="Provider identifier to activate")


@router.get("/llm-settings/providers")
async def get_supported_providers_endpoint():
    """Retrieve supported LLM providers directly from the database."""
    return {
        "providers": get_supported_providers_list(),
    }


@router.get("/llm-settings")
async def get_user_llm_settings(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Retrieve the current user's personal LLM configuration, configured providers list, and supported providers."""
    uid = str(current_user["id"])
    cfg = get_user_llm_config(uid) or {}

    provider = cfg.get("provider", "")
    host = cfg.get("host", "")
    api_key = cfg.get("api_key", "")
    model = cfg.get("model", "")
    models_cache = cfg.get("models_cache", [])

    all_user_providers = get_user_all_provider_configs(uid)

    return {
        "has_configured": bool(provider and model),
        "provider": provider,
        "host": host,
        "model": model,
        "api_key_masked": mask_api_key(api_key),
        "has_api_key": bool(api_key),
        "models_cache": models_cache,
        "configured_providers": all_user_providers,
        "supported_providers": get_supported_providers_list(),
    }


@router.post("/llm-settings/models")
async def fetch_models_for_provider(
    req: FetchModelsRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Fetch live models list from the specified provider using the provided credentials.

    Strict Guardrail:
    This endpoint calls the upstream provider API directly. Users cannot type arbitrary model names;
    they must choose from the models returned by this endpoint.
    """
    uid = str(current_user["id"])
    p = req.provider.strip().lower()

    # If api_key was not sent in request, check if user has a saved key for this provider
    api_key = (req.api_key or "").strip()
    if not api_key:
        cfg = get_user_llm_config(uid, provider_id=p)
        if cfg and cfg.get("api_key"):
            api_key = cfg["api_key"]

    models = await fetch_provider_models(
        provider=p,
        host=req.host,
        api_key=api_key or None,
    )
    return {
        "provider": p,
        "models": models,
        "count": len(models),
        "message": f"Kết nối thành công! Đã tìm thấy {len(models)} models khả dụng.",
    }


@router.put("/llm-settings")
async def update_user_llm_settings(
    req: SaveLLMSettingsRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Save user's chosen provider, host, model, and API key into user_llm_providers table.

    Strict Validation:
    The model name cannot be empty.
    """
    uid = str(current_user["id"])
    res = save_user_llm_config(
        user_id=uid,
        provider=req.provider,
        host=req.host,
        api_key=req.api_key,
        model=req.model,
        models_cache=req.models_cache,
        is_active=req.is_active,
    )
    return {
        "success": True,
        "message": f"Đã lưu cấu hình Nhà cung cấp AI ({res['provider']} - {res['model']}) thành công!",
        "settings": res,
    }


@router.post("/llm-settings/activate")
async def activate_user_provider_endpoint(
    req: ActivateProviderRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Switch active LLM provider for the current user."""
    uid = str(current_user["id"])
    res = set_active_provider(uid, req.provider)
    return {
        "success": True,
        "message": f"Đã kích hoạt nhà cung cấp {req.provider} thành công!",
        "active_provider": res["active_provider"],
    }


@router.delete("/llm-settings/{provider}")
async def delete_user_provider_endpoint(
    provider: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Delete a specific configured LLM provider for the current user."""
    uid = str(current_user["id"])
    res = delete_user_llm_provider(uid, provider)
    return {
        "success": True,
        "message": f"Đã xóa cấu hình nhà cung cấp {provider}.",
        "deleted_provider": res["deleted_provider"],
    }


@router.delete("/llm-settings")
async def delete_user_llm_settings(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Remove all user's personal LLM configurations."""
    uid = str(current_user["id"])
    clear_user_llm_config(uid)
    return {
        "success": True,
        "message": "Đã xóa toàn bộ cấu hình LLM cá nhân.",
    }
