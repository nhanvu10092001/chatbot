"""Unit tests for tool message pruning and on-demand unpruned detail retrieval tool (get_pruned_tool_detail)."""

import sys
from pathlib import Path
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage

BE_DIR = Path(__file__).resolve().parent.parent
if str(BE_DIR) not in sys.path:
    sys.path.insert(0, str(BE_DIR))

from app.agent.context_optimizer import (
    prune_tool_messages,
    get_pruned_tool_detail,
    _PRUNED_TOOL_CACHE,
)


def test_prune_tool_messages_preserves_full_content():
    """Verify prune_tool_messages compresses long ToolMessages while storing raw content in metadata & cache."""
    raw_text = "Important passage line 1\n" + ("Very long detailed RAG chunk data\n" * 20)
    msg1 = ToolMessage(
        content=raw_text,
        tool_call_id="call_rag_123",
        name="search_documents",
        id="msg_1",
    )
    msg2 = ToolMessage(
        content="Current recent tool output",
        tool_call_id="call_recent_456",
        name="python_calculator",
        id="msg_2",
    )

    messages = [
        HumanMessage(content="Query"),
        msg1,
        msg2,
    ]

    pruned = prune_tool_messages(messages, keep_last_n_tools=1, max_char_threshold=50)

    # msg1 should be pruned, msg2 should be kept intact
    assert len(pruned) == 3
    pruned_msg1 = pruned[1]
    assert isinstance(pruned_msg1, ToolMessage)
    assert "[Tool Output Pruned (search_documents, call_id: 'call_rag_123')" in pruned_msg1.content
    assert "get_pruned_tool_detail(tool_call_id='call_rag_123')" in pruned_msg1.content

    # Full content should be preserved in additional_kwargs & cache
    assert pruned_msg1.additional_kwargs.get("full_content") == raw_text
    assert pruned_msg1.additional_kwargs.get("pruned") is True
    assert _PRUNED_TOOL_CACHE.get("call_rag_123") == raw_text

    # msg2 is recent, so it should not be pruned
    pruned_msg2 = pruned[2]
    assert pruned_msg2.content == "Current recent tool output"


def test_get_pruned_tool_detail_by_call_id():
    """Verify get_pruned_tool_detail retrieves the unpruned text using tool_call_id."""
    raw_content = "SECRET DOCUMENT DETAILED CONTENT " * 10
    pruned_msg = ToolMessage(
        content="[Tool Output Pruned]",
        tool_call_id="call_doc_999",
        name="get_document_chunks",
        additional_kwargs={"full_content": raw_content, "pruned": True, "original_name": "get_document_chunks"},
    )

    result = get_pruned_tool_detail.invoke({
        "tool_call_id": "call_doc_999",
        "state": {"messages": [pruned_msg]},
    })
    assert result == raw_content


def test_get_pruned_tool_detail_by_tool_name():
    """Verify get_pruned_tool_detail retrieves the unpruned text by tool_name or when LLM passes tool_name as ID."""
    raw_content = "RAW SEARCH OUTPUT DATA"
    pruned_msg = ToolMessage(
        content="[Tool Output Pruned]",
        tool_call_id="call_web_777",
        name="search_web",
        additional_kwargs={"full_content": raw_content, "pruned": True, "original_name": "search_web"},
    )

    # 1. By explicit tool_name
    res_name = get_pruned_tool_detail.invoke({
        "tool_name": "search_web",
        "state": {"messages": [pruned_msg]},
    })
    assert res_name == raw_content

    # 2. Resilient: LLM passes tool name into tool_call_id field
    res_flexible = get_pruned_tool_detail.invoke({
        "tool_call_id": "search_web",
        "state": {"messages": [pruned_msg]},
    })
    assert res_flexible == raw_content


def test_prune_tool_messages_idempotent_across_steps():
    """Verify that multiple pruning cycles do not overwrite or lose previously pruned content."""
    raw_text = "ORIGINAL BIG TEXT\n" + ("data\n" * 30)
    msg1 = ToolMessage(content=raw_text, tool_call_id="call_step1", name="search_documents")
    msg2 = ToolMessage(content="Step 2 output", tool_call_id="call_step2", name="tool_2")

    # Step 1 pruning
    msgs_step1 = prune_tool_messages([msg1, msg2], keep_last_n_tools=1, max_char_threshold=50)
    assert msgs_step1[0].additional_kwargs["full_content"] == raw_text

    # Step 2 pruning with a third tool message added
    msg3 = ToolMessage(content="Step 3 output", tool_call_id="call_step3", name="tool_3")
    msgs_step2 = prune_tool_messages(msgs_step1 + [msg3], keep_last_n_tools=1, max_char_threshold=50)

    # First message should still retain its original unpruned content
    assert msgs_step2[0].additional_kwargs["full_content"] == raw_text
    assert "[Tool Output Pruned" in msgs_step2[0].content
