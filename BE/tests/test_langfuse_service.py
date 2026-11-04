"""Tests for Langfuse observability service."""

import pytest
from unittest.mock import patch, MagicMock
from app.config import settings


def test_langfuse_disabled_by_default():
    from app.services.langfuse_service import get_langfuse_callback_handler, is_langfuse_enabled

    with patch.object(settings, "langfuse_enabled", False):
        assert is_langfuse_enabled() is False
        handler = get_langfuse_callback_handler(session_id="test_session")
        assert handler is None


def test_langfuse_enabled_without_keys_returns_none():
    from app.services.langfuse_service import get_langfuse_callback_handler, is_langfuse_enabled

    with patch.object(settings, "langfuse_enabled", True), \
         patch.object(settings, "langfuse_public_key", ""), \
         patch.object(settings, "langfuse_secret_key", ""):
        assert is_langfuse_enabled() is False
        handler = get_langfuse_callback_handler(session_id="test_session")
        assert handler is None


def test_langfuse_enabled_with_keys_creates_handler():
    from app.services.langfuse_service import get_langfuse_callback_handler, is_langfuse_enabled

    with patch.object(settings, "langfuse_enabled", True), \
         patch.object(settings, "langfuse_public_key", "pk-lf-test"), \
         patch.object(settings, "langfuse_secret_key", "sk-lf-test"), \
         patch.object(settings, "langfuse_host", "https://cloud.langfuse.com"), \
         patch("app.services.langfuse_service._get_callback_handler_cls") as mock_get_cls:

        mock_handler_cls = MagicMock()
        mock_instance = MagicMock()
        mock_handler_cls.return_value = mock_instance
        mock_get_cls.return_value = mock_handler_cls

        assert is_langfuse_enabled() is True
        handler = get_langfuse_callback_handler(
            session_id="session-123",
            user_id="user-456",
            tags=["unit-test"],
            metadata={"custom_key": "val"},
        )
        assert handler is not None
        mock_handler_cls.assert_called_once()
        call_kwargs = mock_handler_cls.call_args.kwargs
        assert call_kwargs["public_key"] == "pk-lf-test"
        assert call_kwargs["secret_key"] == "sk-lf-test"
        assert call_kwargs["host"] == "https://cloud.langfuse.com"
        assert call_kwargs["session_id"] == "session-123"
        assert call_kwargs["user_id"] == "user-456"
        assert "unit-test" in call_kwargs["tags"]
        assert call_kwargs["metadata"]["custom_key"] == "val"
