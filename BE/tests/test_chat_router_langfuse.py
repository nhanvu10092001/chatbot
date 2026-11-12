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


@pytest.mark.asyncio
async def test_stream_to_ws_updates_langfuse_trace_input_and_output():
    from app.config import settings
    mock_ws = AsyncMock()
    mock_ws.send_json = AsyncMock()

    messages = [Message(role="user", content="Hello world")]

    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content="safe"))
    async def fake_astream(*args, **kwargs):
        chunk = MagicMock()
        chunk.content = "Response from model"
        yield chunk

    mock_llm.astream = fake_astream

    with patch.object(settings, "strict_empty_file_scope", False), \
         patch("app.agent.llm.is_llm_api_key_configured", return_value=True), \
         patch("app.agent.llm.get_llm_for_model", return_value=mock_llm), \
         patch("app.services.chat_stream_service.is_langfuse_enabled", return_value=True), \
         patch("app.services.chat_stream_service.get_langfuse_callback_handler", return_value=MagicMock()), \
         patch("app.services.chat_stream_service.flush_langfuse"), \
         patch("app.services.chat_stream_service.langfuse_context") as mock_lf_ctx, \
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

        with patch("app.services.registry.get_services") as mock_services:
            mock_services.return_value.llm = mock_llm

            await _stream_to_ws(mock_ws, messages, session_id="sess_trace_123", user_id="user_trace_456")

            # Verify input was updated on the trace
            mock_lf_ctx.update_current_trace.assert_any_call(
                name="chat_turn",
                session_id="sess_trace_123",
                user_id="user_trace_456",
                input="Hello world",
                tags=["chat_stream"],
                metadata={"num_messages": 1, "selected_file_ids": []},
            )
            # Verify output was updated on the trace
            mock_lf_ctx.update_current_trace.assert_any_call(
                output="Response from model",
                metadata={"route": "direct"},
            )


@pytest.mark.asyncio
async def test_mcp_client_tool_call_records_observation():
    from app.agent.tools.mcp_client import call_mcp_tool_async

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "result": {
            "content": [{"type": "text", "text": "Passage result from tool"}]
        }
    }

    mock_http_client = AsyncMock()
    mock_http_client.post = AsyncMock(return_value=mock_resp)

    with patch("app.agent.tools.mcp_client._get_async_http_client", return_value=mock_http_client), \
         patch("app.agent.tools.mcp_client.langfuse_context") as mock_lf_ctx:

        res = await call_mcp_tool_async(
            tool_name="search_documents",
            arguments={"query": "test query"},
        )

        assert res == "Passage result from tool"
        mock_lf_ctx.update_current_observation.assert_any_call(
            name="tool:search_documents",
            input={"query": "test query"},
            metadata={"tool_name": "search_documents", "mode": "mcp_async"},
        )
        mock_lf_ctx.update_current_observation.assert_any_call(
            output="Passage result from tool",
        )

