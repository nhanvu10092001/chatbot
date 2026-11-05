"""Unit tests verifying sync vs async isolation across BE Agent tools and services."""

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.agent.tools import get_agent_tools, inspect_image_async


def test_all_agent_tools_define_both_sync_func_and_async_coroutine():
    tools = get_agent_tools()
    assert len(tools) == 17
    for t in tools:
        assert t.func is not None, f"Tool {t.name} is missing sync func"
        assert t.coroutine is not None, f"Tool {t.name} is missing async coroutine"


@pytest.mark.asyncio
async def test_inspect_image_async_uses_ainvoke():
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = AssertionError("Sync llm.invoke must not be called in inspect_image_async!")
    mock_resp = MagicMock()
    mock_resp.content = "Detailed async vision description"
    mock_llm.ainvoke = AsyncMock(return_value=mock_resp)

    mock_services = MagicMock()
    mock_services.llm = mock_llm

    with (
        patch(
            "app.agent.tools.image_tools._load_image_bytes_and_record",
            return_value=(b"fake-image-bytes", {"id": "019a5000-1111", "filename": "chart.png", "width": 800, "height": 600}, "image/png"),
        ),
        patch("app.agent.tools.image_tools.get_services", return_value=mock_services),
    ):
        # 1. Without selected_file_ids in strict mode, storage UUID must be blocked
        denied = await inspect_image_async("019a5000-1111", question="What is on the chart?")
        assert "Access denied" in denied

        # 2. With 019a5000-1111 in turn scope, inspect_image_async must call llm.ainvoke
        scoped_cfg = {"configurable": {"selected_file_ids": ["019a5000-1111"]}}
        result = await inspect_image_async(
            "019a5000-1111", question="What is on the chart?", config=scoped_cfg
        )
        assert "Detailed async vision description" in result
        assert "019a5000-1111" in result
        mock_llm.ainvoke.assert_awaited_once()
