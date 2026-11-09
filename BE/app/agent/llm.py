"""LLM factory with provider-based initialization and dynamic per-model caching."""

import logging
import threading
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

_llm_cache_lock = threading.Lock()
_llm_cache: Dict[Tuple[str, str, float, str], object] = {}


def create_llm(config: dict):
    """Create LLM instance from config dict.

    Args:
        config: Dict with keys: provider, model, temperature,
                plus provider-specific keys (anthropic_api_key, openai_api_key, etc.)
    """
    from app.config import normalize_host_url

    provider = config["provider"]
    model = config["model"]
    temperature = float(config.get("temperature", 0.7))

    if provider == "claude":
        from langchain_anthropic import ChatAnthropic

        anthropic_key = config.get("anthropic_api_key")
        anthropic_url = normalize_host_url(config.get("anthropic_api_url"))
        max_tokens = config.get("max_tokens", 4096)
        logger.info(f"Using ChatAnthropic: {model} (Base URL: {anthropic_url})")
        return ChatAnthropic(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            anthropic_api_key=anthropic_key or None,
            anthropic_api_url=anthropic_url or None,
        )
    else:
        from langchain_openai import ChatOpenAI

        openai_key = config.get("openai_api_key")
        openai_base = normalize_host_url(config.get("openai_api_base"))
        logger.info(f"Using ChatOpenAI: {model} (Base URL: {openai_base})")
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            openai_api_key=openai_key or None,
            openai_api_base=openai_base or None,
        )


def is_llm_api_key_configured() -> bool:
    """Check if an upstream LLM API key has been configured (not empty and not 'test')."""
    import os
    from app.config import settings

    key = (
        os.getenv("UPSTREAM_API_KEY")
        or getattr(settings, "anthropic_api_key", "")
        or getattr(settings, "openai_api_key", "")
        or os.getenv("ANTHROPIC_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or ""
    ).strip()
    return bool(key and key != "test")


def get_llm_for_model(
    model_id: Optional[str] = None,
    temperature: Optional[float] = None,
):
    """Return a cached or newly instantiated LLM for the requested model_id and temperature."""
    from app.config import settings, normalize_host_url

    if not is_llm_api_key_configured():
        raise RuntimeError(
            "Hệ thống chưa được cấu hình API Key cho nhà cung cấp LLM. "
            "Vui lòng liên hệ Quản trị viên (Admin) cấu hình API Key trong mục Cài đặt trước khi chat."
        )

    target_model = (model_id or settings.llm_model or "claude-haiku-1").strip()
    target_temp = round(
        float(temperature if temperature is not None else settings.llm_temperature), 2
    )
    provider = settings.llm_provider or "claude"
    base_url = normalize_host_url(
        settings.anthropic_api_url
        if provider == "claude"
        else settings.openai_api_base
    ) or ""

    cache_key = (provider, target_model, target_temp, base_url)
    with _llm_cache_lock:
        if cache_key in _llm_cache:
            return _llm_cache[cache_key]

        cfg = {
            "provider": provider,
            "model": target_model,
            "temperature": target_temp,
            "max_tokens": settings.llm_max_tokens,
            "anthropic_api_key": settings.anthropic_api_key or None,
            "anthropic_api_url": base_url or None,
            "openai_api_key": settings.openai_api_key or None,
            "openai_api_base": base_url or None,
        }
        instance = create_llm(cfg)
        _llm_cache[cache_key] = instance
        return instance


def clear_llm_cache() -> None:
    """Clear cached LLM instances (e.g., when admin updates upstream proxy settings)."""
    with _llm_cache_lock:
        _llm_cache.clear()
