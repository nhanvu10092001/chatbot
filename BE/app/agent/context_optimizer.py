"""Context optimization utilities for Agentic RAG without extra LLM overhead.

Includes:
1. Tool Message Pruning: Folds/summarizes older ToolMessages in multi-step agent reasoning loops.
2. Chat History Trimming: Sliding window with semantic boundary preserving system and user turns.
3. RAG Passage Layout & Lost-in-the-Middle Reordering: Formats retrieval chunks into token-efficient XML tags
   and sorts top-ranked passages to context boundaries (primacy & recency).
4. Prompt Caching Structure: Static instructions at the top, dynamic context separated cleanly.
"""

import logging
from typing import Any, List, Optional, Sequence
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    AIMessage,
    ToolMessage,
    SystemMessage,
)

logger = logging.getLogger(__name__)


def prune_tool_messages(
    messages: Sequence[BaseMessage],
    keep_last_n_tools: int = 1,
    max_char_threshold: int = 300,
) -> List[BaseMessage]:
    """Prunes older ToolMessage outputs to save context window while preserving recent evidence.

    In multi-step Agentic RAG, intermediate tool results (search outputs, chunk reads)
    accumulate and inflate context tokens exponentially.
    This function replaces lengthy earlier ToolMessage outputs with compact summaries,
    leaving the most recent `keep_last_n_tools` tool results intact.

    Deterministic & zero-LLM-cost.
    """
    if not messages:
        return []

    # Identify all ToolMessages
    tool_msg_indices = [i for i, m in enumerate(messages) if isinstance(m, ToolMessage)]
    if len(tool_msg_indices) <= keep_last_n_tools:
        return list(messages)

    # Indices of tool messages to keep intact (the most recent ones)
    keep_indices = set(tool_msg_indices[-keep_last_n_tools:])

    pruned: List[BaseMessage] = []
    for idx, msg in enumerate(messages):
        if isinstance(msg, ToolMessage):
            content_str = str(msg.content or "")
            if idx not in keep_indices and len(content_str) > max_char_threshold:
                # Extract first line or passage metadata if present
                first_line = content_str.split("\n", 1)[0].strip()
                summary_content = (
                    f"[Tool Output Pruned ({msg.name}): {first_line} | "
                    f"Prior findings referenced. Content folded to optimize context window.]"
                )
                # Preserve tool_call_id, name, and id for LangGraph state consistency
                pruned_tool_msg = ToolMessage(
                    content=summary_content,
                    tool_call_id=msg.tool_call_id,
                    name=msg.name,
                    id=msg.id,
                )
                pruned.append(pruned_tool_msg)
            else:
                pruned.append(msg)
        else:
            pruned.append(msg)

    return pruned


def trim_chat_history(
    messages: Sequence[BaseMessage],
    max_messages: int = 12,
    include_system: bool = True,
) -> List[BaseMessage]:
    """Trims chat history to a sliding window of recent messages while ensuring valid turn structure.

    Ensures:
    1. Preserves SystemMessage at index 0 if include_system=True.
    2. Always starts on a HumanMessage for valid chat model input format.
    3. Keeps the most recent conversational context within `max_messages`.
    4. Deterministic with zero LLM invocations.
    """
    if not messages or len(messages) <= max_messages:
        return list(messages)

    system_msg: Optional[BaseMessage] = None
    chat_msgs: List[BaseMessage] = []

    for m in messages:
        if isinstance(m, SystemMessage) and system_msg is None:
            system_msg = m
        else:
            chat_msgs.append(m)

    # Take the last max_messages
    effective_limit = max(2, max_messages - (1 if system_msg and include_system else 0))
    recent_msgs = chat_msgs[-effective_limit:]

    # Ensure start_on='human'
    first_human_idx = -1
    for idx, m in enumerate(recent_msgs):
        if isinstance(m, HumanMessage):
            first_human_idx = idx
            break

    if first_human_idx != -1:
        recent_msgs = recent_msgs[first_human_idx:]

    final_msgs: List[BaseMessage] = []
    if system_msg and include_system:
        final_msgs.append(system_msg)
    final_msgs.extend(recent_msgs)

    return final_msgs


def reorder_passages_lost_in_the_middle(passages: List[dict[str, Any]]) -> List[dict[str, Any]]:
    """Reorders retrieved passages to mitigate the 'Lost-in-the-Middle' effect.

    LLMs attend best to information placed at the very beginning (primacy effect)
    and at the very end (recency effect) of the context block.
    This alternates placing the highest scoring documents at the top and bottom:
    Input (sorted by score desc): [1, 2, 3, 4, 5]
    Output: [1, 3, 5, 4, 2] (Top 1 at top, Top 2 at bottom, Top 3 near top, etc.)
    """
    if len(passages) <= 2:
        return passages

    reordered: List[dict[str, Any]] = [None] * len(passages)  # type: ignore
    left = 0
    right = len(passages) - 1

    for idx, passage in enumerate(passages):
        if idx % 2 == 0:
            reordered[left] = passage
            left += 1
        else:
            reordered[right] = passage
            right -= 1

    return [p for p in reordered if p is not None]


def format_passages_xml(
    passages: List[dict[str, Any]],
    query: str,
    latency_ms: int = 0,
    filter_filename: Optional[str] = None,
    filter_file_ids: Optional[List[str]] = None,
    reranker: Optional[str] = None,
    apply_lost_in_the_middle: bool = True,
) -> str:
    """Formats retrieved passages into clean, token-efficient XML tags.

    XML tags (`<passage ...>`) consume 15-20% fewer tokens than repeated markdown headers
    and provide unambiguous semantic boundary delimiters for modern LLMs.
    """
    if not passages:
        filter_note = ""
        if filter_file_ids:
            filter_note = f" (filtered by file_ids={filter_file_ids})"
        elif filter_filename:
            filter_note = f" (filtered by file='{filter_filename}')"
        return f"Query: '{query}'{filter_note}. Result: No relevant passages found."

    processed_passages = passages
    if apply_lost_in_the_middle:
        # Keep original passage id labels for citations but reorder layout positions
        processed_passages = reorder_passages_lost_in_the_middle(passages)

    header_parts = [
        f"Query: '{query}'",
        f"Passages returned: {len(passages)}",
        f"Latency: {latency_ms}ms",
    ]
    if filter_file_ids:
        header_parts.append(f"Filter file_ids: {filter_file_ids}")
    elif filter_filename:
        header_parts.append(f"Filter: file='{filter_filename}'")
    if reranker:
        header_parts.append(f"Reranker: {reranker}")

    header_str = " | ".join(header_parts)

    passage_blocks = []
    for p in processed_passages:
        p_id = p.get("original_id") or p.get("id") or 1
        file_id = p.get("file_id") or p.get("unique_filename") or ""
        fname = p.get("filename", "unknown")
        chunk_id = p.get("chunk_id", 0)
        content = (p.get("content") or "").strip()

        score_attrs = []
        if file_id:
            score_attrs.append(f'file_id="{file_id}"')
        if p.get("rerank_score") is not None:
            score_attrs.append(f'rerank="{p["rerank_score"]:.4f}"')
        if p.get("mmr_rank") is not None:
            score_attrs.append(f'mmr_rank="{p["mmr_rank"]}"')
        if p.get("hybrid_rrf_score") is not None:
            score_attrs.append(f'rrf="{p["hybrid_rrf_score"]:.4f}"')
        elif p.get("relevance_score") is not None:
            score_attrs.append(f'sim="{p["relevance_score"]:.4f}"')

        score_attr_str = (" " + " ".join(score_attrs)) if score_attrs else ""

        # Format with compact tag structure
        passage_blocks.append(
            f'<passage id="{p_id}" file="{fname}" chunk="{chunk_id}"{score_attr_str}>\n'
            f"{content}\n"
            f"</passage>"
        )

    return f"{header_str}\n\n" + "\n\n".join(passage_blocks)
