"""Langfuse Observability & Tracing Service.

Provides centralized management for Langfuse CallbackHandler creation,
trace tagging, session correlation, and safe flushing for LangGraph,
LangChain, and subagent executions.
"""

import logging
from typing import Any, Dict, List, Optional

from app.config import settings

logger = logging.getLogger("BE.services.langfuse_service")

_CallbackHandler = None
_callback_import_attempted = False
_langfuse_client_initialized = False


def _ensure_langfuse_client() -> None:
    """Initialize global Langfuse client for SDK v3+ when needed."""
    global _langfuse_client_initialized
    if _langfuse_client_initialized:
        return
    try:
        from langfuse import Langfuse
        Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
            release=settings.langfuse_release,
        )
        _langfuse_client_initialized = True
    except Exception as e:
        logger.debug(f"Langfuse client init skipped or failed: {e}")


def _get_callback_handler_cls():
    """Lazily import CallbackHandler from langfuse.callback."""
    global _CallbackHandler, _callback_import_attempted
    if _CallbackHandler is not None:
        return _CallbackHandler
    if _callback_import_attempted:
        return None

    _callback_import_attempted = True
    try:
        from langfuse.callback import CallbackHandler
        _CallbackHandler = CallbackHandler
        return _CallbackHandler
    except ImportError:
        try:
            from langfuse.langchain import CallbackHandler
            _CallbackHandler = CallbackHandler
            return _CallbackHandler
        except ImportError:
            logger.warning("Langfuse package is not installed. Tracing is disabled.")
            return None
    except Exception as e:
        logger.warning(f"Failed to import Langfuse CallbackHandler: {e}")
        return None


def is_langfuse_enabled() -> bool:
    """Return True if Langfuse tracing is active and validly configured."""
    active = settings.is_langfuse_active
    if active:
        # Ensure credentials are also exported to os.environ for langfuse.decorators
        import os
        if settings.langfuse_public_key and not os.getenv("LANGFUSE_PUBLIC_KEY"):
            os.environ["LANGFUSE_PUBLIC_KEY"] = settings.langfuse_public_key
        if settings.langfuse_secret_key and not os.getenv("LANGFUSE_SECRET_KEY"):
            os.environ["LANGFUSE_SECRET_KEY"] = settings.langfuse_secret_key
        if settings.langfuse_host and not os.getenv("LANGFUSE_HOST"):
            os.environ["LANGFUSE_HOST"] = settings.langfuse_host
    return active


def get_langfuse_callback_handler(
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[Any]:
    """Create a new Langfuse CallbackHandler for an execution run.

    Args:
        session_id: Client conversation/session ID to group multi-turn dialogs.
        user_id: User identifier if available.
        tags: List of tags for categorizing traces in the Langfuse dashboard.
        metadata: Arbitrary key-value metadata to attach to the trace.

    Returns:
        CallbackHandler instance if configured and enabled, else None.
    """
    if not is_langfuse_enabled():
        return None

    handler_cls = _get_callback_handler_cls()
    if handler_cls is None:
        return None

    default_tags = ["agentic-retrieval"]
    if tags:
        merged_tags = list(set(default_tags + tags))
    else:
        merged_tags = default_tags

    base_metadata: Dict[str, Any] = {
        "embeddings_model": settings.embeddings_model,
        "recursion_limit": settings.recursion_limit,
    }
    if metadata:
        base_metadata.update(metadata)

    try:
        handler = handler_cls(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
            release=settings.langfuse_release,
            session_id=session_id,
            user_id=user_id or "anonymous",
            tags=merged_tags,
            metadata=base_metadata,
        )
        return handler
    except TypeError:
        # Langfuse SDK v3+ CallbackHandler only accepts (public_key, trace_context)
        # and reads credentials/host from the global Langfuse client.
        try:
            _ensure_langfuse_client()
            handler = handler_cls(public_key=settings.langfuse_public_key)
            return handler
        except Exception as e:
            logger.warning(f"Failed to initialize Langfuse v3+ CallbackHandler: {e}", exc_info=True)
            return None
    except Exception as e:
        logger.warning(f"Failed to initialize Langfuse CallbackHandler: {e}", exc_info=True)
        return None


def flush_langfuse(handler: Optional[Any] = None) -> None:
    """Flush pending Langfuse trace events safely without throwing exceptions."""
    if handler is not None:
        try:
            if hasattr(handler, "flush") and callable(handler.flush):
                handler.flush()
        except Exception as e:
            logger.debug(f"Langfuse handler flush ignored exception: {e}")

    try:
        from langfuse.decorators import langfuse_context
        langfuse_context.flush()
    except Exception:
        pass

    try:
        from langfuse import get_client
        client = get_client()
        if client and hasattr(client, "flush") and callable(client.flush):
            client.flush()
    except Exception:
        pass
