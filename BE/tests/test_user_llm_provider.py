"""
Unit tests for per-user LLM provider configuration and strict no-fallback behavior.
"""

import pytest
from unittest.mock import patch, MagicMock

from app.services.llm_provider_service import (
    SUPPORTED_PROVIDERS,
    mask_api_key,
    build_user_langchain_model,
)
from app.agent.llm import get_llm_for_model, is_llm_api_key_configured
from llm_utils_llm.factories.llm_factory import LLMFactory


def test_supported_providers_catalog():
    """Verify all 10 LangChain providers are registered in the catalog."""
    expected_providers = {
        "openai",
        "anthropic",
        "google_genai",
        "groq",
        "mistral",
        "ollama",
        "deepseek",
        "openrouter",
        "together",
        "custom_openai",
    }
    assert set(SUPPORTED_PROVIDERS.keys()) == expected_providers
    for pid, meta in SUPPORTED_PROVIDERS.items():
        assert meta["id"] == pid
        assert meta["name"]
        assert meta["default_host"]
        assert isinstance(meta["requires_api_key"], bool)


def test_mask_api_key():
    """Verify API key masking handles various key lengths safely."""
    assert mask_api_key("") == ""
    assert mask_api_key(None) == ""
    assert mask_api_key("short") == "••••••••"
    masked = mask_api_key("sk-proj-1234567890abcdef")
    assert masked.startswith("sk-p")
    assert masked.endswith("cdef")
    assert "••••" in masked


def test_strict_no_fallback_without_user():
    """Verify get_llm_for_model strictly raises RuntimeError when user_id is missing."""
    with pytest.raises(RuntimeError, match="Yêu cầu xác định người dùng"):
        get_llm_for_model("gpt-4o", user_id=None)

    assert is_llm_api_key_configured(None) is False


def test_strict_no_fallback_unconfigured_user():
    """Verify get_llm_for_model raises RuntimeError if the user has no LLM config."""
    with patch("app.services.llm_provider_service.get_user_llm_config", return_value=None):
        with pytest.raises(RuntimeError, match="chưa cấu hình Nhà cung cấp LLM"):
            get_llm_for_model("claude-sonnet-4-6", user_id="user_123")

        assert is_llm_api_key_configured("user_123") is False


def test_configured_user_initialization():
    """Verify configured user creates a model using user's specific provider and api key."""
    fake_config = {
        "provider": "groq",
        "host": "https://api.groq.com/openai/v1",
        "api_key": "",
        "model": "llama-3.3-70b-versatile",
    }
    with patch("app.services.llm_provider_service.get_user_llm_config", return_value=fake_config):
        assert is_llm_api_key_configured("user_123") is True
        
        # Test model creation with mock
        with patch("app.services.llm_provider_service.build_user_langchain_model") as mock_build:
            mock_build.return_value = MagicMock()
            llm = get_llm_for_model(model_id=None, temperature=0.7, user_id="user_123")
            assert llm is not None
            mock_build.assert_called_once_with(
                provider="groq",
                host="https://api.groq.com/openai/v1",
                api_key="",
                model="llama-3.3-70b-versatile",
                temperature=0.7,
            )


def test_llm_factory_supports_all_providers():
    """Verify LLMFactory registers all 10 LangChain provider adapters."""
    LLMFactory._try_register_common_providers()
    providers = LLMFactory._providers
    for prov in [
        "openai",
        "anthropic",
        "google_genai",
        "groq",
        "mistral",
        "ollama",
        "deepseek",
        "openrouter",
        "together",
        "custom_openai",
    ]:
        assert prov in providers, f"Provider {prov} missing in LLMFactory"


def test_get_supported_providers_list_returns_all_providers():
    """Verify get_supported_providers_list returns full list of providers."""
    from app.services.llm_provider_service import get_supported_providers_list
    providers = get_supported_providers_list()
    assert len(providers) >= 10
    provider_ids = [p["id"] for p in providers]
    assert "openai" in provider_ids
    assert "anthropic" in provider_ids
    assert "google_genai" in provider_ids
    assert "groq" in provider_ids
    assert "ollama" in provider_ids

