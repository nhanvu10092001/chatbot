"""Context optimization utilities for Agentic RAG without extra LLM overhead.

Includes:
1. Tool Message Pruning: Folds/summarizes older ToolMessages in multi-step agent reasoning loops.
2. Chat History Trimming: Sliding window with semantic boundary preserving system and user turns.
3. RAG Passage Layout & Lost-in-the-Middle Reordering: Formats retrieval chunks into token-efficient XML tags
   and sorts top-ranked passages to context boundaries (primacy & recency).
4. Prompt Caching Structure: Static instructions at the top, dynamic context separated cleanly.
"""

import logging
from typing import Annotated, Any, Dict, List, Optional, Sequence
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    AIMessage,
    ToolMessage,
    SystemMessage,
)
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

logger = logging.getLogger(__name__)

# In-memory lookup cache for unpruned tool outputs across steps
_PRUNED_TOOL_CACHE: Dict[str, str] = {}
_MAX_PRUNED_CACHE_SIZE = 1000


def prune_tool_messages(
    messages: Sequence[BaseMessage],
    max_char_threshold: int = 300,
    keep_recent_turns: int = 10,
) -> List[BaseMessage]:
    """Prunes older ToolMessage outputs to save context window while preserving recent turns.

    Turn-Aware Pruning:
    1 turn = 1 user chat turn (demarcated by HumanMessage).
    1. Tool calls within the most recent N turns (`keep_recent_turns`, default 1) are NEVER pruned.
       This ensures the agent maintains full access to all evidence, document chunks,
       file contents, and search outputs retrieved during active/recent conversation turns.
    2. Only ToolMessages from distant/older turns (prior to the cutoff HumanMessage) are compacted
       into structured summaries if their content length exceeds `max_char_threshold`.
    3. If there are no HumanMessages (e.g. system-only or raw tool tests), all messages are treated
       as the active turn and kept intact unless `keep_recent_turns <= 0`.

    The original full content is preserved in `additional_kwargs["full_content"]`
    and in `_PRUNED_TOOL_CACHE` so the agent can retrieve it on demand via `get_pruned_tool_detail`.

    Deterministic & zero-LLM-cost.
    """
    if not messages:
        return []

    # 1. Identify all ToolMessages
    tool_msg_indices = [i for i, m in enumerate(messages) if isinstance(m, ToolMessage)]
    if not tool_msg_indices:
        return list(messages)

    # 2. Determine protected turn cutoff index based on HumanMessages (1 turn = 1 user chat turn)
    protected_indices = set()
    if keep_recent_turns > 0:
        human_indices = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
        if human_indices:
            target_turn_count = min(keep_recent_turns, len(human_indices))
            cutoff_idx = human_indices[-target_turn_count]
            protected_indices.update(i for i in tool_msg_indices if i >= cutoff_idx)
        else:
            # If no HumanMessage is present, protect all tool messages by default
            protected_indices.update(tool_msg_indices)

    # If all tool messages are protected, return as-is
    if len(protected_indices) == len(tool_msg_indices):
        return list(messages)

    pruned: List[BaseMessage] = []
    for idx, msg in enumerate(messages):
        if isinstance(msg, ToolMessage):
            existing_kwargs = getattr(msg, "additional_kwargs", {}) or {}
            already_pruned = bool(existing_kwargs.get("pruned", False))
            stored_full = existing_kwargs.get("full_content")

            content_str = str(msg.content or "")
            full_content = stored_full if stored_full is not None else content_str

            if idx not in protected_indices:
                if already_pruned:
                    # Already pruned in a previous hook execution; preserve intact
                    pruned.append(msg)
                elif len(content_str) > max_char_threshold:
                    # Extract first line or passage metadata if present
                    first_line = content_str.split("\n", 1)[0].strip()
                    if len(first_line) > 150:
                        first_line = first_line[:147] + "..."

                    tool_call_id = getattr(msg, "tool_call_id", "") or ""
                    tool_name = getattr(msg, "name", "tool") or "tool"

                    summary_content = (
                        f"[Tool Output Pruned ({tool_name}, call_id: '{tool_call_id}'): {first_line} | "
                        f"Content folded to optimize context window. Use `get_pruned_tool_detail(tool_call_id='{tool_call_id}')` "
                        f"if you require the complete unpruned details.]"
                    )

                    # Store full content in cache
                    if tool_call_id:
                        if len(_PRUNED_TOOL_CACHE) >= _MAX_PRUNED_CACHE_SIZE:
                            oldest_key = next(iter(_PRUNED_TOOL_CACHE))
                            _PRUNED_TOOL_CACHE.pop(oldest_key, None)
                        _PRUNED_TOOL_CACHE[tool_call_id] = full_content

                    pruned_kwargs = dict(existing_kwargs)
                    pruned_kwargs["full_content"] = full_content
                    pruned_kwargs["pruned"] = True
                    pruned_kwargs["original_name"] = tool_name

                    # Preserve tool_call_id, name, and id for LangGraph state consistency
                    pruned_tool_msg = ToolMessage(
                        content=summary_content,
                        tool_call_id=tool_call_id,
                        name=tool_name,
                        id=msg.id,
                        additional_kwargs=pruned_kwargs,
                    )
                    pruned.append(pruned_tool_msg)
                else:
                    pruned.append(msg)
            else:
                pruned.append(msg)
        else:
            pruned.append(msg)

    return pruned


@tool
def get_pruned_tool_detail(
    tool_call_id: Optional[str] = None,
    tool_name: Optional[str] = None,
    state: Annotated[dict, InjectedState] = None,
) -> str:
    """Retrieve the full, unpruned content of a previously folded or pruned tool result.

    Use this tool when a previous tool execution (e.g., `search_documents`, `get_document_chunks`,
    `read_webpage`, or `execute_python`) was pruned to save context window tokens, but you now require
    the complete findings, exact passages, or detailed data to answer accurately.

    Args:
        tool_call_id: The specific `call_id` mentioned in the pruned tool message summary (e.g. 'call_...').
        tool_name: (Optional) The name of the tool if `tool_call_id` is unknown (e.g. 'search_documents').
    """
    effective_id = (tool_call_id or "").strip()
    effective_name = (tool_name or "").strip()

    if not effective_id and not effective_name:
        return "Error: Please provide either 'tool_call_id' or 'tool_name' to retrieve pruned output."

    # 1. Search in-memory cache by tool_call_id
    if effective_id and effective_id in _PRUNED_TOOL_CACHE:
        return _PRUNED_TOOL_CACHE[effective_id]

    # 2. Search state messages
    messages = state.get("messages", []) if (state and isinstance(state, dict)) else []

    # Check if effective_id matches a tool_call_id in state
    if effective_id:
        for msg in reversed(messages):
            if isinstance(msg, ToolMessage) and getattr(msg, "tool_call_id", None) == effective_id:
                full = getattr(msg, "additional_kwargs", {}).get("full_content")
                if full:
                    return full

    # Check if effective_id was actually passed as a tool name (common LLM behavior)
    target_name = effective_name or effective_id
    available_pruned = []
    for msg in reversed(messages):
        if isinstance(msg, ToolMessage):
            msg_name = getattr(msg, "name", "") or getattr(msg, "additional_kwargs", {}).get("original_name", "")
            is_pruned = (
                getattr(msg, "additional_kwargs", {}).get("pruned", False)
                or getattr(msg, "tool_call_id", None) in _PRUNED_TOOL_CACHE
            )
            if is_pruned:
                available_pruned.append(f"{msg_name} (call_id: '{getattr(msg, 'tool_call_id', '')}')")
            if msg_name == target_name:
                full = getattr(msg, "additional_kwargs", {}).get("full_content")
                if not full and getattr(msg, "tool_call_id", None) in _PRUNED_TOOL_CACHE:
                    full = _PRUNED_TOOL_CACHE[getattr(msg, "tool_call_id")]
                if full:
                    return full

    if available_pruned:
        return (
            f"No unpruned content found for '{effective_id or target_name}'. "
            f"Available pruned tool outputs in context: {', '.join(available_pruned)}."
        )

    return f"No pruned tool outputs found in context matching '{effective_id or target_name}'."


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

    # Known security & guardrail warnings that indicate an adversarial turn or safety violation
    known_security_warning_patterns = (
        "security system warning",
        "detected a potential prompt injection",
        "cảnh báo an toàn",
        "cảnh báo bảo mật",
        "vi phạm quy tắc an toàn",
        "vi phạm chính sách bảo mật",
        "vi phạm chuẩn mực",
        "quy định pháp luật",
        "prompt injection or jailbreak attempt",
        "your request cannot be processed",
    )

    # Common automated technical error strings to discard from assistant history
    known_error_patterns = (
        "an error occurred during processing",
        "mất kết nối với máy chủ",
        "connection lost while generating",
        "internal server error",
        "error during agent execution",
        "connection error",
        "quá trình phản hồi đã bị dừng",
        "cannot send a request, as the client has been closed",
        "client has been closed",
        "failed to generate",
    )

    extracted: List[tuple[str, Any]] = []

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

        # Content string conversion & multimodal block preservation
        content_str = ""
        has_multimodal_images = False
        multimodal_blocks: List[dict[str, Any]] = []

        if isinstance(c, str):
            content_str = c.strip()
        elif isinstance(c, list):
            # Multimodal content block list
            parts = []
            for part in c:
                if isinstance(part, dict):
                    p_type = part.get("type")
                    if p_type == "text":
                        parts.append(str(part.get("text") or ""))
                        multimodal_blocks.append(part)
                    elif p_type == "image_url":
                        has_multimodal_images = True
                        multimodal_blocks.append(part)
                    else:
                        multimodal_blocks.append(part)
                elif isinstance(part, str):
                    parts.append(part)
                    multimodal_blocks.append({"type": "text", "text": part})
            content_str = "".join(parts).strip()
        elif c is not None:
            content_str = str(c).strip()

        # Reject empty content (must have text or multimodal images)
        if not content_str and not has_multimodal_images:
            logger.debug(f"sanitize_messages: Discarding empty message for role={r}")
            continue

        # Check for known assistant error messages and security refusal warnings
        normalized_role = "user" if r in ("user", "human") else ("assistant" if r in ("assistant", "model", "ai") else r)
        if normalized_role == "assistant":
            lower_c = content_str.lower()
            if any(sec_pat in lower_c for sec_pat in known_security_warning_patterns):
                logger.debug(f"sanitize_messages: Discarding security warning in assistant turn: '{content_str[:50]}...'")
                # Quarantining: Also discard the preceding malicious user turn that provoked this security warning,
                # ensuring that subsequent turns are completely clean and free of injection poison.
                if extracted and extracted[-1][0] == "user":
                    dropped_user = extracted.pop()
                    logger.debug(f"sanitize_messages: Quarantined preceding adversarial user turn: '{str(dropped_user[1])[:50]}...'")
                continue
            if any(err_pat in lower_c for err_pat in known_error_patterns):
                logger.debug(f"sanitize_messages: Discarding known error message in assistant turn: '{content_str[:50]}...'")
                continue

        effective_content: Any = (
            multimodal_blocks if (has_multimodal_images and normalized_role == "user") else content_str
        )
        extracted.append((normalized_role, effective_content))

    if not extracted:
        return []

    # Merge consecutive same-role messages & build valid BaseMessage objects
    def _to_content_blocks(cnt: Any) -> list[dict[str, Any]]:
        if isinstance(cnt, str):
            return [{"type": "text", "text": cnt}] if cnt else []
        if isinstance(cnt, list):
            res = []
            for item in cnt:
                if isinstance(item, dict):
                    res.append(item)
                elif isinstance(item, str) and item:
                    res.append({"type": "text", "text": item})
            return res
        return [{"type": "text", "text": str(cnt)}] if cnt else []

    normalized: List[BaseMessage] = []
    system_msg: Optional[SystemMessage] = None

    for role, content_val in extracted:
        if role == "system":
            sys_text = content_val if isinstance(content_val, str) else str(content_val)
            if system_msg is None:
                system_msg = SystemMessage(content=sys_text)
            else:
                system_msg.content = f"{system_msg.content}\n\n{sys_text}"
            continue

        if not normalized:
            # First message MUST be HumanMessage for valid conversation start
            if role == "user":
                normalized.append(HumanMessage(content=content_val))
            else:
                lead_summary = content_val if isinstance(content_val, str) else str(content_val)
                logger.debug(f"sanitize_messages: Dropping orphaned leading assistant message: '{lead_summary[:40]}...'")
            continue

        last_msg = normalized[-1]
        if role == "user":
            if isinstance(last_msg, HumanMessage):
                # Consecutive user messages: merge into one
                if isinstance(last_msg.content, str) and isinstance(content_val, str):
                    last_msg.content = f"{last_msg.content}\n\n{content_val}".strip()
                else:
                    merged_blocks = _to_content_blocks(last_msg.content) + _to_content_blocks(content_val)
                    if all(b.get("type") == "text" for b in merged_blocks):
                        last_msg.content = "\n\n".join(b.get("text", "").strip() for b in merged_blocks if b.get("text")).strip()
                    else:
                        last_msg.content = merged_blocks
            else:
                normalized.append(HumanMessage(content=content_val))
        elif role == "assistant":
            ast_text = content_val if isinstance(content_val, str) else str(content_val)
            if isinstance(last_msg, AIMessage):
                # Consecutive assistant messages: merge into one
                last_msg.content = f"{last_msg.content}\n\n{ast_text}".strip()
            else:
                normalized.append(AIMessage(content=ast_text))

    # Assemble final list with system message (if any)
    final_messages: List[BaseMessage] = []
    if system_msg:
        final_messages.append(system_msg)
    final_messages.extend(normalized)

    return final_messages


def prune_older_image_blocks(messages: Sequence[BaseMessage]) -> List[BaseMessage]:
    """Prune large base64 data URLs in older HumanMessages while preserving images in the active user turn.

    Prevents context token bloat and HTTP payload errors across multi-turn chat sessions.
    The agent still retains `inspect_image` tool access for inspecting prior turn assets.
    """
    if not messages:
        return []

    # Find the index of the latest HumanMessage with multimodal images
    last_img_human_idx = -1
    for idx, m in enumerate(messages):
        if isinstance(m, HumanMessage) and isinstance(m.content, list):
            if any(isinstance(b, dict) and b.get("type") == "image_url" for b in m.content):
                last_img_human_idx = idx

    if last_img_human_idx <= 0:
        return list(messages)

    result: List[BaseMessage] = []
    for idx, m in enumerate(messages):
        if idx < last_img_human_idx and isinstance(m, HumanMessage) and isinstance(m.content, list):
            new_blocks: list[dict[str, Any]] = []
            has_pruned_img = False
            for b in m.content:
                if isinstance(b, dict) and b.get("type") == "image_url":
                    img_info = b.get("image_url")
                    url_str = str(img_info.get("url") if isinstance(img_info, dict) else img_info or "")
                    if url_str.startswith("data:"):
                        has_pruned_img = True
                        new_blocks.append({"type": "text", "text": "[Attached image from prior turn (already inspected)]"})
                    else:
                        new_blocks.append(b)
                elif isinstance(b, dict):
                    new_blocks.append(b)
                elif isinstance(b, str):
                    new_blocks.append({"type": "text", "text": b})

            if has_pruned_img and all(nb.get("type") == "text" for nb in new_blocks):
                flattened = "\n\n".join(nb.get("text", "").strip() for nb in new_blocks if nb.get("text")).strip()
                result.append(HumanMessage(content=flattened, id=getattr(m, "id", None)))
            else:
                result.append(HumanMessage(content=new_blocks, id=getattr(m, "id", None)))
        else:
            result.append(m)
    return result


def trim_chat_history(
    messages: Sequence[BaseMessage],
    max_messages: int = 12,
    include_system: bool = True,
    prune_prior_images: bool = True,
) -> List[BaseMessage]:
    """Trims chat history to a sliding window of recent messages while ensuring valid turn structure.

    Ensures:
    1. Sanitizes and normalizes messages (no empty content, alternating roles, multimodal support).
    2. Preserves SystemMessage at index 0 if include_system=True.
    3. Always starts on a HumanMessage for valid chat model input format.
    4. Keeps the most recent conversational context within `max_messages`.
    5. Prunes large base64 image data URLs from older turns to prevent context bloat.
    6. Deterministic with zero LLM invocations.
    """
    if not messages:
        return []

    sanitized = sanitize_and_normalize_messages(messages)
    if not sanitized or len(sanitized) <= max_messages:
        return prune_older_image_blocks(sanitized) if prune_prior_images else sanitized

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

    if prune_prior_images:
        final_msgs = prune_older_image_blocks(final_msgs)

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


def _passage_locator(p: dict) -> str:
    """Compact page/slide/sheet/line locator for a retrieved passage (e.g. ``p.3-4``)."""
    if p.get("locator"):
        return str(p["locator"]).replace('"', "").replace("'", "")
    meta = p.get("metadata") if isinstance(p.get("metadata"), dict) else p
    parts = []

    def _rng(prefix, a, b):
        if a is None:
            return None
        return f"{prefix}{a}" if b in (None, a) else f"{prefix}{a}-{b}"

    if meta.get("sheet_name"):
        parts.append(f"sheet:{meta['sheet_name']}")
    for a, b, prefix in (
        ("page_start", "page_end", "p."),
        ("slide_start", "slide_end", "slide "),
        ("line_start", "line_end", "L"),
    ):
        r = _rng(prefix, meta.get(a), meta.get(b))
        if r:
            parts.append(r)
    return ", ".join(parts).replace('"', "").replace("'", "")


def format_passages_xml(
    passages: List[dict[str, Any]],
    query: str,
    latency_ms: int = 0,
    filter_filename: Optional[str] = None,
    filter_file_ids: Optional[List[str]] = None,
    reranker: Optional[str] = None,
    apply_lost_in_the_middle: bool = True,
    include_scores: bool = False,
) -> str:
    """Formats retrieved passages into clean, token-efficient XML tags.

    XML tags (`<passage ...>`) consume 15-20% fewer tokens than repeated markdown headers
    and provide unambiguous semantic boundary delimiters for modern LLMs.

    By default (`include_scores=False`), raw rerank, RRF, MMR, and similarity scores are
    omitted from the LLM prompt to eliminate token bloat and prevent model attention bias,
    while full score metadata is preserved in tool `_meta` for frontend citation display.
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
    if reranker and include_scores:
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
        locator = _passage_locator(p)
        if locator:
            score_attrs.append(f'loc="{locator}"')
        if include_scores:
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
