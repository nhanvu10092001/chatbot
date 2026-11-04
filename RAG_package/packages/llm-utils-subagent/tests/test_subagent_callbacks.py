"""Tests ensuring SubagentTool propagates callbacks to child LLM, ReAct agent, or Graph."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from langchain_core.messages import AIMessage
from llm_utils_subagent.tool_wrapper import SubagentTool


@pytest.mark.asyncio
async def test_subagent_simple_mode_propagates_callbacks():
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="Simple subagent response"))

    tool = SubagentTool(
        name="simple_sub",
        description="Simple test subagent",
        system_prompt="Test persona",
        llm=mock_llm,
        mode="simple",
    )

    mock_run_manager = MagicMock()
    mock_child_callbacks = MagicMock()
    mock_run_manager.get_child.return_value = mock_child_callbacks

    result = await tool._arun(query="Analyze query", run_manager=mock_run_manager)

    assert result == "Simple subagent response"
    mock_llm.ainvoke.assert_called_once()
    _, call_kwargs = mock_llm.ainvoke.call_args
    passed_config = call_kwargs.get("config", {})
    assert passed_config.get("callbacks") == mock_child_callbacks
    assert "subagent:simple_sub" in passed_config.get("tags", [])


@pytest.mark.asyncio
async def test_subagent_react_mode_propagates_callbacks():
    mock_llm = MagicMock()
    tool = SubagentTool(
        name="react_sub",
        description="ReAct test subagent",
        system_prompt="Test persona",
        llm=mock_llm,
        mode="react",
        tools=[MagicMock()],
    )

    mock_run_manager = MagicMock()
    mock_child_callbacks = MagicMock()
    mock_run_manager.get_child.return_value = mock_child_callbacks

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={
        "messages": [AIMessage(content="ReAct subagent result")]
    })

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("langgraph.prebuilt.create_react_agent", lambda *args, **kwargs: mock_agent)
        result = await tool._arun(query="Run task", run_manager=mock_run_manager)

    assert result == "ReAct subagent result"
    mock_agent.ainvoke.assert_called_once()
    _, call_kwargs = mock_agent.ainvoke.call_args
    passed_config = call_kwargs.get("config", {})
    assert passed_config.get("callbacks") == mock_child_callbacks
    assert "subagent:react_sub" in passed_config.get("tags", [])
