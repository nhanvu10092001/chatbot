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
                model="llama-3.3-70b-versatile",
                api_key="",
                host="https://api.groq.com/openai/v1",
                temperature=0.7,
                thinking_mode=False,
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


def test_user_multiple_providers_linking():
    """Verify that a user can configure multiple providers in DB, and retrieve/switch them."""
    from app.services.llm_provider_service import (
        save_user_llm_config,
        get_user_llm_config,
        get_user_all_provider_configs,
        set_active_provider,
        delete_user_llm_provider,
    )
    from app.services.auth_service import ensure_seed_data_sync
    ensure_seed_data_sync()

    test_uid = "01940000-0000-7000-8000-000000000099"
    # Ensure test user exists in DB
    from app.database import SessionLocal
    from app.models.auth import User
    with SessionLocal() as db:
        u = db.query(User).filter(User.id == test_uid).first()
        if not u:
            u = User(
                id=test_uid,
                email="multi_provider_test@domain.local",
                username="multi_test_user",
                password_hash="argon2id$mock",
                role="user",
            )
            db.add(u)
            db.commit()

    # 1. User configures OpenAI
    save_user_llm_config(
        user_id=test_uid,
        provider="openai",
        host="https://api.openai.com/v1",
        api_key="sk-test-openai-key-12345678",
        model="gpt-4o",
        is_active=True,
    )

    # 2. User configures Anthropic (now user has 2 providers)
    save_user_llm_config(
        user_id=test_uid,
        provider="anthropic",
        host="https://api.anthropic.com",
        api_key="sk-ant-test-key-12345678",
        model="claude-3-5-sonnet",
        is_active=True,  # sets anthropic as active
    )

    # 3. User configures Ollama
    save_user_llm_config(
        user_id=test_uid,
        provider="ollama",
        host="http://localhost:11434",
        api_key=None,
        model="llama3.2",
        is_active=False,  # Ollama configured but not active
    )

    # Verify all 3 providers are linked to this user
    all_configs = get_user_all_provider_configs(test_uid)
    assert len(all_configs) >= 3
    configured_ids = [c["provider"] for c in all_configs]
    assert "openai" in configured_ids
    assert "anthropic" in configured_ids
    assert "ollama" in configured_ids

    # Active config should be anthropic
    active_cfg = get_user_llm_config(test_uid)
    assert active_cfg is not None
    assert active_cfg["provider"] == "anthropic"
    assert active_cfg["model"] == "claude-3-5-sonnet"

    # Switch active provider to openai
    set_active_provider(test_uid, "openai")
    active_cfg = get_user_llm_config(test_uid)
    assert active_cfg["provider"] == "openai"
    assert active_cfg["model"] == "gpt-4o"

    # Delete ollama provider
    delete_user_llm_provider(test_uid, "ollama")
    remaining_configs = get_user_all_provider_configs(test_uid)
    rem_ids = [c["provider"] for c in remaining_configs]
    assert "ollama" not in rem_ids
    assert "openai" in rem_ids


def test_custom_openai_max_tokens_default():
    """Verify custom_openai provider defaults max_tokens to 1_000_000."""
    from llm_utils_llm import LLMFactory

    instance = LLMFactory.create_llm({
        "provider": "custom_openai",
        "model": "gemini-3.8-flash-low",
        "host": "http://localhost:8080/v1",
    })
    assert getattr(instance, "max_tokens", None) == 1_000_000


def test_custom_openai_max_tokens_override():
    """Verify custom_openai provider honors custom max_tokens parameter."""
    from llm_utils_llm import LLMFactory

    instance = LLMFactory.create_llm({
        "provider": "custom_openai",
        "model": "gemini-3.8-flash-low",
        "host": "http://localhost:8080/v1",
        "max_tokens": 500_000,
    })
    assert getattr(instance, "max_tokens", None) == 500_000



