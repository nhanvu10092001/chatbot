"""LLM factory with per-user dynamic initialization and multi-tenant caching across LangChain providers."""

from __future__ import annotations

import hashlib
import logging
import threading
from typing import Any, Dict, Optional, Tuple

from app.agent.patch_langchain import apply_langchain_patches

# Ensure provider patches are active
apply_langchain_patches()

logger = logging.getLogger(__name__)

_llm_cache_lock = threading.Lock()
# Cache key: (user_id, provider, model, round(temperature, 2), host, key_hash, thinking_mode)
_llm_cache: Dict[Tuple[str, str, str, float, str, str, bool], Any] = {}


def _is_closed_client(obj: Any) -> bool:
    """Helper to evaluate whether an HTTP client or SDK client is closed (handles property and method)."""
    if obj is None:
        return False
    if hasattr(obj, "is_closed"):
        prop = getattr(obj, "is_closed")
        try:
            return bool(prop() if callable(prop) else prop)
        except Exception:
            return False
    return False


def _is_llm_instance_closed(instance: Any) -> bool:
    """Check if the underlying HTTP or async transport of a LangChain model is closed."""
    if instance is None:
        return True

    # 1. Check root_async_client (OpenAI, Groq, Mistral, etc.)
    root_async = getattr(instance, "root_async_client", None)
    if root_async is not None:
        if _is_closed_client(root_async):
            return True
        underlying = getattr(root_async, "_client", None)
        if _is_closed_client(underlying):
            return True

    # 2. Check async_client directly (Anthropic, etc.)
    async_client = getattr(instance, "async_client", None)
    if async_client is not None:
        if _is_closed_client(async_client):
            return True
        underlying = getattr(async_client, "_client", None)
        if _is_closed_client(underlying):
            return True

    # 3. Check http_async_client
    http_async = getattr(instance, "http_async_client", None)
    if _is_closed_client(http_async):
        return True

    # 4. Check client (sync) if applicable
    sync_client = getattr(instance, "client", None)
    if _is_closed_client(sync_client):
        return True

    return False


def is_llm_api_key_configured(user_id: Optional[str] = None) -> bool:
    """Check if the user has configured their personal LLM provider, host, and model."""
    if not user_id:
        return False
    from app.services.llm_provider_service import get_user_llm_config, SUPPORTED_PROVIDERS

    cfg = get_user_llm_config(user_id)
    if not cfg:
        return False
    provider = cfg.get("provider", "").lower()
    model = cfg.get("model", "")
    api_key = cfg.get("api_key", "")
    if not provider or not model:
        return False
    meta = SUPPORTED_PROVIDERS.get(provider, {})
    if meta.get("requires_api_key", True) and not api_key:
        return False
    return True


def get_llm_for_model(
    model_id: Optional[str] = None,
    temperature: Optional[float] = None,
    user_id: Optional[str] = None,
    thinking_mode: bool = False,
):
    """Return a cached or newly instantiated LangChain LLM for the requested user and model.

    Strict No-Fallback Rule:
    Every LLM call must be initialized using the user's personal configuration.
    If the user has not configured their LLM settings, raises RuntimeError immediately.
    """
    clean_uid = (user_id or "").strip()
    if not clean_uid:
        raise RuntimeError(
            "Yêu cầu xác định người dùng (User ID) để tải cấu hình LLM cá nhân."
        )

    from app.services.llm_provider_service import (
        get_user_llm_config,
        get_user_all_provider_configs,
        SUPPORTED_PROVIDERS,
        build_user_langchain_model,
    )

    user_cfg = None
    # If a specific model was requested, check if it belongs to one of user's configured providers
    if model_id and str(model_id).strip():
        req_m = str(model_id).strip()
        all_provs = get_user_all_provider_configs(clean_uid)
        for p in all_provs:
            if p.get("model") == req_m or any(
                (isinstance(m, dict) and (m.get("id") == req_m or m.get("name") == req_m))
                for m in p.get("models_cache", [])
            ):
                user_cfg = get_user_llm_config(clean_uid, provider_id=p.get("provider"))
                break

    if not user_cfg:
        user_cfg = get_user_llm_config(clean_uid)

    if not user_cfg or not user_cfg.get("provider") or not user_cfg.get("model"):
        raise RuntimeError(
            "Bạn chưa cấu hình Nhà cung cấp LLM (Provider, API Key, Model). "
            "Vui lòng vào Cài đặt (Settings) -> mục 'Nhà cung cấp AI' để cấu hình trước khi bắt đầu chat."
        )

    provider = user_cfg["provider"].lower()
    meta = SUPPORTED_PROVIDERS.get(provider, {})
    api_key = user_cfg.get("api_key", "").strip()

    if meta.get("requires_api_key", True) and not api_key:
        raise RuntimeError(
            f"Bạn chưa nhập API Key cho {meta.get('name', provider)}. "
            "Vui lòng vào Cài đặt -> 'Nhà cung cấp AI' để nhập API Key."
        )

    # Effective model is user's configured model, or turn-specific model_id if compatible
    effective_model = (model_id or user_cfg.get("model") or "").strip()
    if effective_model == "claude-sonnet-4-6" and provider != "anthropic":
        effective_model = (user_cfg.get("model") or "").strip()
    if not effective_model:
        effective_model = user_cfg["model"]

    target_temp = round(float(temperature if temperature is not None else 0.7), 2)
    host = (user_cfg.get("host") or meta.get("default_host") or "").strip()
    key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16] if api_key else "nokey"

    cache_key = (clean_uid, provider, effective_model, target_temp, host, key_hash, bool(thinking_mode))

    with _llm_cache_lock:
        if cache_key in _llm_cache:
            cached_instance = _llm_cache[cache_key]
            if not _is_llm_instance_closed(cached_instance):
                return cached_instance
            logger.warning(
                f"Cached LangChain Chat Model for user={clean_uid} | model={effective_model} has a closed HTTP client. Discarding and recreating."
            )
            _llm_cache.pop(cache_key, None)
            try:
                import langchain_openai.chat_models._client_utils as cu
                cu._cached_async_httpx_client.cache_clear()
                cu._cached_sync_httpx_client.cache_clear()
            except Exception:
                pass

        logger.info(
            f"Instantiating LangChain Chat Model for user={clean_uid} | provider={provider} | "
            f"model={effective_model} | host={host} | thinking_mode={thinking_mode}"
        )
        build_kwargs: Dict[str, Any] = {
            "provider": provider,
            "model": effective_model,
            "api_key": api_key or None,
            "host": host or None,
            "temperature": target_temp,
            "thinking_mode": thinking_mode,
        }
        if "max_tokens" in user_cfg:
            build_kwargs["max_tokens"] = int(user_cfg["max_tokens"])
        instance = build_user_langchain_model(**build_kwargs)
        _llm_cache[cache_key] = instance
        return instance


def clear_user_llm_cache(user_id: Optional[str] = None) -> None:
    """Clear cached LLM instances for a specific user or all users."""
    with _llm_cache_lock:
        if user_id:
            keys_to_del = [k for k in _llm_cache.keys() if k[0] == str(user_id).strip()]
            for k in keys_to_del:
                _llm_cache.pop(k, None)
        else:
            _llm_cache.clear()
        try:
            import langchain_openai.chat_models._client_utils as cu
            cu._cached_async_httpx_client.cache_clear()
            cu._cached_sync_httpx_client.cache_clear()
        except Exception:
            pass
