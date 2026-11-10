"""Tests verifying Langfuse callback injection into chat streaming."""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from app.schemas.chat import Message
from app.services.chat_stream_service import stream_chat_to_ws as _stream_to_ws


@pytest.mark.asyncio
async def test_stream_to_ws_injects_langfuse_callback_direct_route():
    mock_ws = AsyncMock()
    mock_ws.send_json = AsyncMock()

    messages = [Message(role="user", content="Hello world")]
    mock_handler = MagicMock()

    with patch("app.agent.llm.is_llm_api_key_configured", return_value=True), \
         patch("app.services.chat_stream_service.get_langfuse_callback_handler", return_value=mock_handler) as mock_get_handler, \
         patch("app.services.chat_stream_service.flush_langfuse") as mock_flush, \
         patch("app.services.cache_service.get_cache_service") as mock_cache_fn, \
         patch("app.services.router_service.get_router_service") as mock_router_fn:

        mock_cache = MagicMock()
        mock_cache.get = AsyncMock(return_value=None)
        mock_cache_fn.return_value = mock_cache

        mock_router = MagicMock()
        mock_route_res = MagicMock()
        mock_route_res.route = "direct"
        mock_route_res.reason = "greeting"
        mock_router.route.return_value = mock_route_res
        mock_router_fn.return_value = mock_router

        mock_llm = MagicMock()
        async def fake_astream(*args, **kwargs):
            chunk = MagicMock()
            chunk.content = "Hi there!"
            yield chunk

        mock_llm.astream = fake_astream
        with patch("app.services.registry.get_services") as mock_services:
            mock_services.return_value.llm = mock_llm

            await _stream_to_ws(mock_ws, messages, session_id="test_session_id", user_id="user_1")

            mock_get_handler.assert_called_once_with(
                session_id="test_session_id",
                user_id="user_1",
                tags=["chat_stream"],
                metadata={"num_messages": 1, "selected_file_ids": []},
            )
            mock_flush.assert_called_once_with(mock_handler)
