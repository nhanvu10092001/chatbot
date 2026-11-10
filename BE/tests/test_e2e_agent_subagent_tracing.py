"""End-to-end test verifying Main Agent -> Subagent trace propagation."""

import pytest
from typing import Any, List, Optional
from unittest.mock import MagicMock
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.outputs import ChatResult, ChatGeneration
from langgraph.prebuilt import create_react_agent


class MockCallbackHandler(BaseCallbackHandler):
    """Callback handler for testing trace propagation."""
    pass


class MockChatModel(BaseChatModel):
    responses: list
    idx: int = 0
    tools: list = []
    invoked_configs: list = []

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[Any] = None,
        **kwargs: Any,
    ) -> ChatResult:
        resp = self.responses[self.idx % len(self.responses)]
        self.idx += 1
        return ChatResult(generations=[ChatGeneration(message=resp)])

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[Any] = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._generate(messages, stop, run_manager, **kwargs)

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return MockChatModel(responses=self.responses, idx=self.idx, tools=tools, invoked_configs=self.invoked_configs)

    @property
    def _llm_type(self) -> str:
        return "mock"


@pytest.mark.asyncio
async def test_agent_and_subagent_hierarchy():
    # 1. Define subagent
    sub_model = MockChatModel(responses=[AIMessage(content="Subagent synthesis: 42")])
    subagent = create_react_agent(sub_model, tools=[])

    # 2. Define delegation tool that propagates config
    received_sub_configs = []

    @tool
    async def delegate_to_analyst(query: str, config: RunnableConfig) -> str:
        """Delegates task to document analyst subagent."""
        sub_cfg = dict(config)
        sub_cfg.setdefault("tags", []).append("subagent:document_analyst")
        received_sub_configs.append(sub_cfg)
        res = await subagent.ainvoke({"messages": [HumanMessage(content=query)]}, config=sub_cfg)
        return res["messages"][-1].content

    # 3. Main agent calling delegation tool
    main_resps = [
        AIMessage(
            content="",
            tool_calls=[{"name": "delegate_to_analyst", "args": {"query": "Find facts"}, "id": "tc_1"}]
        ),
        AIMessage(content="Final synthesized answer"),
    ]
    main_model = MockChatModel(responses=main_resps)
    coordinator = create_react_agent(main_model, tools=[delegate_to_analyst])

    # 4. Invoke with root callback
    mock_callback = MockCallbackHandler()
    root_config = {
        "callbacks": [mock_callback],
        "metadata": {"session_id": "session_root"},
        "tags": ["main_agent"],
    }

    res = await coordinator.ainvoke({"messages": [HumanMessage(content="Start")]}, config=root_config)

    # 5. Verify subagent received the callback and tags
    assert len(received_sub_configs) == 1
    sub_cfg = received_sub_configs[0]
    cb_obj = sub_cfg.get("callbacks")
    if hasattr(cb_obj, "handlers"):
        assert mock_callback in cb_obj.handlers
    else:
        assert mock_callback in cb_obj
    assert "subagent:document_analyst" in sub_cfg.get("tags", [])
    assert "main_agent" in sub_cfg.get("tags", [])
    assert res["messages"][-1].content == "Final synthesized answer"
