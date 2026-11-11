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


def sanitize_and_normalize_messages(
    messages: Sequence[Any],
) -> List[BaseMessage]:
    """Sanitizes and normalizes conversation messages to prevent LLM API 400 errors and context poisoning.

    Guarantees:
    1. Removes empty messages (whitespace-only or empty content).
    2. Removes failed/error messages (marked with error=True or known error fallbacks).
    3. Merges consecutive same-role messages (e.g., Human + Human -> single Human with joined text).
    4. Enforces strict alternating role sequence: HumanMessage -> AIMessage -> HumanMessage.
    5. Strips orphaned leading AIMessages so conversation always begins with a HumanMessage.
    6. Ensures every message content is a non-empty string.
    """
    if not messages:
        return []

    # Common automated error strings to discard from assistant history
    known_error_patterns = (
        "an error occurred during processing",
        "mất kết nối với máy chủ",
        "connection lost while generating",
        "internal server error",
        "error during agent execution",
        "connection error",
        "quá trình phản hồi đã bị dừng",
        "security system warning",
        "detected a potential prompt injection",
        "your request cannot be processed",
        "cannot send a request, as the client has been closed",
        "client has been closed",
        "failed to generate",
    )

    extracted: List[tuple[str, str]] = []

    for m in messages:
        # Extract role, content, and error flag
        if hasattr(m, "role"):
            r = str(m.role).lower()
            c = getattr(m, "content", "")
            err = bool(
                getattr(m, "error", False)
                or getattr(m, "errorMessage", None)
                or getattr(m, "error_message", None)
                or getattr(m, "status", None) == "failed"
            )
        elif isinstance(m, HumanMessage):
            r = "user"
            c = m.content
            err = False
        elif isinstance(m, AIMessage):
            r = "assistant"
            c = m.content
            resp_meta = getattr(m, "response_metadata", {}) or {}
            err = bool(
                getattr(m, "error", False)
                or (isinstance(resp_meta, dict) and resp_meta.get("error"))
            )
        elif isinstance(m, SystemMessage):
            r = "system"
            c = m.content
            err = False
        elif isinstance(m, dict):
            r = str(m.get("role", "")).lower()
            c = m.get("content", "")
            err = bool(
                m.get("error")
                or m.get("errorMessage")
                or m.get("error_message")
                or m.get("status") == "failed"
            )
        else:
            c = str(m)
            r = "user"
            err = False

        if err:
            logger.debug("sanitize_messages: Discarding message flagged with error=True")
            continue

        # Content string conversion
        content_str = ""
        if isinstance(c, str):
            content_str = c.strip()
        elif isinstance(c, list):
            # Multimodal content block list
            parts = []
            for part in c:
                if isinstance(part, dict) and part.get("type") == "text":
                    parts.append(part.get("text", ""))
                elif isinstance(part, str):
                    parts.append(part)
            content_str = "".join(parts).strip()
        elif c is not None:
            content_str = str(c).strip()

        # Reject empty content
        if not content_str:
            logger.debug(f"sanitize_messages: Discarding empty message for role={r}")
            continue

        # Check for known assistant error messages
        normalized_role = "user" if r in ("user", "human") else ("assistant" if r in ("assistant", "model", "ai") else r)
        if normalized_role == "assistant":
            lower_c = content_str.lower()
            if any(err_pat in lower_c for err_pat in known_error_patterns):
                logger.debug(f"sanitize_messages: Discarding known error message in assistant turn: '{content_str[:50]}...'")
                continue

        extracted.append((normalized_role, content_str))

    if not extracted:
        return []

    # Merge consecutive same-role messages & build valid BaseMessage objects
    normalized: List[BaseMessage] = []
    system_msg: Optional[SystemMessage] = None

    for role, text in extracted:
        if role == "system":
            if system_msg is None:
                system_msg = SystemMessage(content=text)
            else:
                system_msg.content = f"{system_msg.content}\n\n{text}"
            continue

        if not normalized:
            # First message MUST be HumanMessage for valid conversation start
            if role == "user":
                normalized.append(HumanMessage(content=text))
            else:
                logger.debug(f"sanitize_messages: Dropping orphaned leading assistant message: '{text[:40]}...'")
            continue

        last_msg = normalized[-1]
        if role == "user":
            if isinstance(last_msg, HumanMessage):
                # Consecutive user messages: merge into one
                last_msg.content = f"{last_msg.content}\n\n{text}".strip()
            else:
                normalized.append(HumanMessage(content=text))
        elif role == "assistant":
            if isinstance(last_msg, AIMessage):
                # Consecutive assistant messages: merge into one
                last_msg.content = f"{last_msg.content}\n\n{text}".strip()
            else:
                normalized.append(AIMessage(content=text))

    # Assemble final list with system message (if any)
    final_messages: List[BaseMessage] = []
    if system_msg:
        final_messages.append(system_msg)
    final_messages.extend(normalized)

    return final_messages


def trim_chat_history(
    messages: Sequence[BaseMessage],
    max_messages: int = 12,
    include_system: bool = True,
) -> List[BaseMessage]:
    """Trims chat history to a sliding window of recent messages while ensuring valid turn structure.

    Ensures:
    1. Sanitizes and normalizes messages (no empty content, alternating roles).
    2. Preserves SystemMessage at index 0 if include_system=True.
    3. Always starts on a HumanMessage for valid chat model input format.
    4. Keeps the most recent conversational context within `max_messages`.
    5. Deterministic with zero LLM invocations.
    """
    if not messages:
        return []

    sanitized = sanitize_and_normalize_messages(messages)
    if not sanitized or len(sanitized) <= max_messages:
        return sanitized

    system_msg: Optional[BaseMessage] = None
    chat_msgs: List[BaseMessage] = []

    for m in sanitized:
        if isinstance(m, SystemMessage) and system_msg is None:
            system_msg = m
        else:
            chat_msgs.append(m)

    effective_limit = max(2, max_messages - (1 if system_msg and include_system else 0))
    recent_msgs = chat_msgs[-effective_limit:]

    # Ensure starts on HumanMessage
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
