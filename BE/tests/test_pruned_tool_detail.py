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
    """Verify prune_tool_messages compresses long ToolMessages in older turns while storing raw content in metadata & cache."""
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
        HumanMessage(content="Turn 1 Query"),
        msg1,
        AIMessage(content="Turn 1 Response"),
        HumanMessage(content="Turn 2 Query"),
        msg2,
    ]

    pruned = prune_tool_messages(messages, max_char_threshold=50, keep_recent_turns=1)

    # msg1 in Turn 1 should be pruned, msg2 in Turn 2 (current turn) should be kept intact
    assert len(pruned) == 5
    pruned_msg1 = pruned[1]
    assert isinstance(pruned_msg1, ToolMessage)
    assert "[Tool Output Pruned (search_documents, call_id: 'call_rag_123')" in pruned_msg1.content
    assert "get_pruned_tool_detail(tool_call_id='call_rag_123')" in pruned_msg1.content

    # Full content should be preserved in additional_kwargs & cache
    assert pruned_msg1.additional_kwargs.get("full_content") == raw_text
    assert pruned_msg1.additional_kwargs.get("pruned") is True
    assert _PRUNED_TOOL_CACHE.get("call_rag_123") == raw_text

    # msg2 is in the recent turn (Turn 2), so it should not be pruned
    pruned_msg2 = pruned[4]
    assert pruned_msg2.content == "Current recent tool output"


def test_turn_aware_pruning_preserves_current_turn_tools():
    """Verify tool calls in the active/current chat turn are kept intact while distant turns are pruned."""
    msg_old = ToolMessage(
        content="Old turn heavy search output\n" * 10,
        tool_call_id="call_old_1",
        name="search_documents",
        id="msg_old",
    )
    msg_cur1 = ToolMessage(
        content="Current turn heavy search output\n" * 10,
        tool_call_id="call_cur_1",
        name="search_documents",
        id="msg_cur1",
    )
    msg_cur2 = ToolMessage(
        content="Current turn todo plan\n" * 10,
        tool_call_id="call_cur_2",
        name="write_todos",
        id="msg_cur2",
    )

    messages = [
        HumanMessage(content="Turn 1 query"),
        msg_old,
        AIMessage(content="Turn 1 response"),
        HumanMessage(content="Turn 2 current query"),
        msg_cur1,
        msg_cur2,
    ]

    pruned = prune_tool_messages(messages, max_char_threshold=50, keep_recent_turns=1)

    # msg_old in Turn 1 should be pruned
    assert "[Tool Output Pruned (search_documents, call_id: 'call_old_1')" in pruned[1].content
    assert pruned[1].additional_kwargs.get("pruned") is True

    # msg_cur1 and msg_cur2 in Turn 2 (current turn) MUST be kept completely intact
    assert pruned[4].content == "Current turn heavy search output\n" * 10
    assert pruned[4].additional_kwargs.get("pruned") is not True
    assert pruned[5].content == "Current turn todo plan\n" * 10
    assert pruned[5].additional_kwargs.get("pruned") is not True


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
    """Verify that multiple pruning cycles do not overwrite or lose previously pruned content across turns."""
    raw_text = "ORIGINAL BIG TEXT\n" + ("data\n" * 30)
    msg1 = ToolMessage(content=raw_text, tool_call_id="call_step1", name="search_documents")
    msg2 = ToolMessage(content="Step 2 output", tool_call_id="call_step2", name="tool_2")

    # Turn 1
    msgs_turn1 = [HumanMessage(content="Turn 1"), msg1, AIMessage(content="Ans 1")]
    # Turn 2
    msgs_turn2 = msgs_turn1 + [HumanMessage(content="Turn 2"), msg2]

    # Prune with keep_recent_turns=1 (Turn 1 pruned, Turn 2 kept)
    msgs_step1 = prune_tool_messages(msgs_turn2, max_char_threshold=50, keep_recent_turns=1)
    assert msgs_step1[1].additional_kwargs["full_content"] == raw_text
    assert "[Tool Output Pruned" in msgs_step1[1].content

    # Turn 3 added
    msg3 = ToolMessage(content="Step 3 output", tool_call_id="call_step3", name="tool_3")
    msgs_turn3 = msgs_step1 + [HumanMessage(content="Turn 3"), msg3]
    msgs_step2 = prune_tool_messages(msgs_turn3, max_char_threshold=50, keep_recent_turns=1)

    # First message should still retain its original unpruned content
    assert msgs_step2[1].additional_kwargs["full_content"] == raw_text
    assert "[Tool Output Pruned" in msgs_step2[1].content


def test_turn_based_pruning_multi_turn_strict():
    """Verify pruning strictly adheres to 1 turn = 1 user chat turn (HumanMessage)."""
    # Turn 1: 3 big tool calls
    t1_tools = [
        ToolMessage(content="Turn 1 big output 1 " * 20, tool_call_id="c_1_1", name="tool_1_1"),
        ToolMessage(content="Turn 1 big output 2 " * 20, tool_call_id="c_1_2", name="tool_1_2"),
        ToolMessage(content="Turn 1 big output 3 " * 20, tool_call_id="c_1_3", name="tool_1_3"),
    ]
    # Turn 2: 2 big tool calls
    t2_tools = [
        ToolMessage(content="Turn 2 big output 1 " * 20, tool_call_id="c_2_1", name="tool_2_1"),
        ToolMessage(content="Turn 2 big output 2 " * 20, tool_call_id="c_2_2", name="tool_2_2"),
    ]
    # Turn 3 (Active Turn): 4 big tool calls
    t3_tools = [
        ToolMessage(content="Turn 3 big output 1 " * 20, tool_call_id="c_3_1", name="tool_3_1"),
        ToolMessage(content="Turn 3 big output 2 " * 20, tool_call_id="c_3_2", name="tool_3_2"),
        ToolMessage(content="Turn 3 big output 3 " * 20, tool_call_id="c_3_3", name="tool_3_3"),
        ToolMessage(content="Turn 3 big output 4 " * 20, tool_call_id="c_3_4", name="tool_3_4"),
    ]

    messages = [
        HumanMessage(content="User turn 1"),
        *t1_tools,
        AIMessage(content="Agent turn 1 reply"),
        HumanMessage(content="User turn 2"),
        *t2_tools,
        AIMessage(content="Agent turn 2 reply"),
        HumanMessage(content="User turn 3"),
        *t3_tools,
    ]

    # Case A: keep_recent_turns=1 -> Turn 1 & 2 tools pruned, Turn 3 tools intact
    pruned_1 = prune_tool_messages(messages, max_char_threshold=50, keep_recent_turns=1)
    # Turn 1 tools (indices 1, 2, 3) must all be pruned
    for idx in (1, 2, 3):
        assert pruned_1[idx].additional_kwargs.get("pruned") is True
        assert "[Tool Output Pruned" in pruned_1[idx].content
    # Turn 2 tools (indices 6, 7) must all be pruned
    for idx in (6, 7):
        assert pruned_1[idx].additional_kwargs.get("pruned") is True
        assert "[Tool Output Pruned" in pruned_1[idx].content
    # Turn 3 tools (indices 10, 11, 12, 13) must all be kept completely unpruned!
    for idx in (10, 11, 12, 13):
        assert pruned_1[idx].additional_kwargs.get("pruned") is not True
        assert "Turn 3 big output" in pruned_1[idx].content

    # Case B: keep_recent_turns=2 -> Turn 1 tools pruned, Turn 2 & 3 tools intact
    pruned_2 = prune_tool_messages(messages, max_char_threshold=50, keep_recent_turns=2)
    for idx in (1, 2, 3):
        assert pruned_2[idx].additional_kwargs.get("pruned") is True
    for idx in (6, 7, 10, 11, 12, 13):
        assert pruned_2[idx].additional_kwargs.get("pruned") is not True

