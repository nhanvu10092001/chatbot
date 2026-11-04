"""Tests ensuring that subagents spawned via DeepAgent receive Langfuse config & callbacks."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from app.agent.graph import create_traced_task_tool


@pytest.mark.asyncio
async def test_traced_task_tool_propagates_config_and_callbacks():
    mock_sub_agent = MagicMock()
    mock_sub_agent.ainvoke = AsyncMock(return_value={
        "messages": [AIMessage(content="Subagent deep analysis completed.")],
        "files": {},
    })

    agents = {"document_analyst": mock_sub_agent}
    task_tool = create_traced_task_tool(agents, other_agents_string=["- document_analyst: analyst"])

    fake_callback = MagicMock()
    incoming_config: RunnableConfig = {
        "callbacks": [fake_callback],
        "metadata": {"session_id": "test_session_123"},
        "tags": ["parent_tag"],
    }

    result = await task_tool.ainvoke(
        {
            "name": "task",
            "args": {
                "description": "Analyze document chunks",
                "subagent_type": "document_analyst",
                "state": {"messages": [], "files": {}},
            },
            "id": "call_123",
            "type": "tool_call",
        },
        config=incoming_config,
    )

    mock_sub_agent.ainvoke.assert_called_once()
    called_state, called_kwargs = mock_sub_agent.ainvoke.call_args
    passed_config = called_kwargs.get("config", {})

    # Check callbacks were propagated
    assert passed_config.get("callbacks") == [fake_callback]
    # Check subagent metadata and tags were attached
    assert passed_config.get("metadata", {}).get("subagent_name") == "document_analyst"
    assert "subagent:document_analyst" in passed_config.get("tags", [])
    assert "parent_tag" in passed_config.get("tags", [])
