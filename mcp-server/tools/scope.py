"""Per-turn file scope, user identity, and LLM content extraction helpers for Agent tools."""

import logging
from typing import List, Optional
from langchain_core.runnables import RunnableConfig

logger = logging.getLogger(__name__)


def _extract_text_from_llm_content(content: object) -> str:
    """Extract clean human-readable text from LangChain AIMessage content (handling thinking blocks)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        text_parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                text_parts.append(item)
            elif isinstance(item, dict):
                if item.get("type") == "text" and item.get("text"):
                    text_parts.append(str(item["text"]))
                elif "content" in item and isinstance(item["content"], str):
                    text_parts.append(item["content"])
        if text_parts:
            return "\n".join(text_parts).strip()
    return str(content or "")


def _get_turn_user_id(config: Optional[RunnableConfig]) -> Optional[str]:
    """Extract the authenticated user_id for the current turn from RunnableConfig."""
    cfg_dict = config.get("configurable", {}) if (config and isinstance(config, dict)) else {}
    uid = cfg_dict.get("user_id")
    return str(uid).strip() if uid else None


def _get_turn_scope(config: Optional[RunnableConfig]) -> tuple[bool, List[str]]:
    """Extract the active per-turn file scope from RunnableConfig.

    Returns `(is_scoped, allowed_file_ids)`:
    - When `selected_file_ids` is non-empty: `(True, clean_ids)`
    - When `selected_file_ids` is empty or omitted:
      - If `strict_empty_file_scope` is True: `(True, [])` (0 files accessible in this turn)
      - Otherwise (`strict_empty_file_scope` is False): `(False, [])` (all indexed files accessible)
    """
    from app.config import settings

    cfg_dict = config.get("configurable", {}) if (config and isinstance(config, dict)) else {}
    raw_ids = cfg_dict.get("selected_file_ids")
    strict_empty = cfg_dict.get(
        "strict_empty_file_scope",
        getattr(settings, "strict_empty_file_scope", True),
    )

    clean_ids: List[str] = []
    if raw_ids and isinstance(raw_ids, list):
        for fid in raw_ids:
            s = str(fid).strip() if fid else ""
            if s and s not in clean_ids:
                clean_ids.append(s)

    thread_file_ids = cfg_dict.get("thread_file_ids") or []
    if thread_file_ids and isinstance(thread_file_ids, list):
        for fid in thread_file_ids:
            s = str(fid).strip() if fid else ""
            if s and s not in clean_ids:
                clean_ids.append(s)

    if clean_ids:
        return True, clean_ids
    if strict_empty:
        return True, []
    return False, []


def _resolve_effective_file_ids(
    file_id: Optional[str],
    file_ids: Optional[List[str]],
    config: Optional[RunnableConfig],
) -> tuple[bool, Optional[List[str]], List[str]]:
    """Resolve and enforce hard per-turn file access control for tool calls.

    Returns `(is_allowed, effective_file_ids, unauthorized_ids)`:
    - `is_allowed`: False if the turn scope denies access (empty strict scope or all explicit IDs are outside allowed scope).
    - `effective_file_ids`: List of UUIDv7 `file_id`s to filter the underlying query by, or `None` if unrestricted and no explicit filter was given.
    - `unauthorized_ids`: List of explicit `file_id`s requested by the agent that are outside the current turn's allowed scope.
    """
    explicit: List[str] = []
    if file_id and str(file_id).strip():
        explicit.append(str(file_id).strip())
    if file_ids:
        for fid in file_ids:
            s = str(fid).strip() if fid else ""
            if s and s not in explicit:
                explicit.append(s)

    is_scoped, allowed_ids = _get_turn_scope(config)
    if not is_scoped:
        return True, (explicit if explicit else None), []

    if not allowed_ids:
        return False, [], explicit

    allowed_set = set(allowed_ids)
    if not explicit:
        return True, list(allowed_ids), []

    effective = [fid for fid in explicit if fid in allowed_set]
    unauthorized = [fid for fid in explicit if fid not in allowed_set]
    if not effective:
        return False, [], unauthorized
    return True, effective, unauthorized


def get_llm_from_config(config: Optional[RunnableConfig], *, fallback_to_global: bool = False):
    """Build and return the user's configured LangChain LLM from per-turn RunnableConfig.

    Reads ``user_id`` from ``config["configurable"]`` and looks up that user's
    active LLM provider + model in the shared PostgreSQL ``user_llm_providers``
    table (same DB used by the FastAPI BE).

    Args:
        config: The ``RunnableConfig`` forwarded from the MCP ``tools/call``
            request (populated by ``BE/app/agent/tools/mcp_client.py``).
        fallback_to_global: When ``True`` and the per-user LLM cannot be
            resolved, fall back to the global ``services.llm`` singleton
            (usually ``None`` in the MCP server container – treat as a
            last-resort option only).

    Returns:
        A LangChain ``BaseChatModel`` instance, or ``None`` if the user has
        not configured an LLM yet.

    Raises:
        RuntimeError: If ``user_id`` is missing from ``config`` (strict mode).
    """
    user_id = _get_turn_user_id(config)
    if not user_id:
        logger.warning("get_llm_from_config: no user_id in configurable – cannot build per-user LLM")
        if fallback_to_global:
            from app.services.registry import get_services
            return get_services().llm
        return None

    try:
        from app.services.llm_provider_service import get_user_llm_config, build_user_langchain_model

        llm_cfg = get_user_llm_config(user_id)
        if not llm_cfg:
            logger.warning(f"get_llm_from_config: user '{user_id}' has no LLM configured")
            return None

        llm = build_user_langchain_model(
            provider=llm_cfg["provider"],
            model=llm_cfg["model"],
            api_key=llm_cfg.get("api_key") or None,
            host=llm_cfg.get("host") or None,
        )
        logger.debug(
            f"get_llm_from_config: built LLM provider='{llm_cfg['provider']}' "
            f"model='{llm_cfg['model']}' for user '{user_id}'"
        )
        return llm
    except Exception as exc:
        logger.error(f"get_llm_from_config: failed to build LLM for user '{user_id}': {exc}", exc_info=True)
        if fallback_to_global:
            from app.services.registry import get_services
            return get_services().llm
        return None


def _is_storage_ref_allowed(
    ref_id_or_key: str,
    config: Optional[RunnableConfig],
) -> bool:
    """Check whether a storage `file_id` or ephemeral `chat-temp/...` key is accessible in the current turn."""
    clean = (ref_id_or_key or "").strip()
    if clean.startswith("chat-temp/"):
        return True
    is_scoped, allowed_ids = _get_turn_scope(config)
    if not is_scoped:
        return True
    return clean in set(allowed_ids)
