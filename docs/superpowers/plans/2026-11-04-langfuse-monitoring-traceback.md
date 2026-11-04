# Langfuse Monitoring and Traceback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate Langfuse observability (full trace tree, latency, token usage, tool executions, and exception tracebacks) into the FastAPI backend and LangGraph Deep Agent with zero overhead on failure, environment/YAML-driven configuration, and session-grouped traces.

**Architecture:** 
1. Create a dedicated `LangfuseService` (`BE/app/services/langfuse_service.py`) that encapsulates `langfuse.callback.CallbackHandler`, handling credentials, session tagging, trace metadata, and async/background flushing.
2. Extend `BE/app/config.py` and `BE/graph_rag_config.yaml` to support `langfuse` configuration (`enabled`, `public_key`, `secret_key`, `host`, `environment`, `release`).
3. Inject the Langfuse callback into both the LangGraph Agentic Retrieval pipeline (`astream_events`) and Direct LLM streaming in `BE/app/routers/chat_router.py`.
4. Transmit `session_id` from `FE/src/App.tsx` via WebSocket so that multi-turn dialogs group into clean user sessions in the Langfuse UI.
5. Provide Docker Compose and `.env.docker.example` configurations for connecting to either Langfuse Cloud (`https://cloud.langfuse.com`) or self-hosted Langfuse.

**Tech Stack:** 
- Python 3.11+, Langfuse Python SDK (`langfuse>=2.0.0`)
- LangChain Core (`langchain-core>=0.3.0`), LangGraph (`langgraph>=0.1.0`)
- FastAPI, WebSockets
- React 19 / TypeScript (FE)
- Docker Compose

**Spec:** `docs/superpowers/plans/2026-11-04-langfuse-monitoring-traceback.md`

## Global Constraints

- **Non-blocking / Graceful Degradation:** If Langfuse credentials are missing, invalid, or the Langfuse server is unreachable, the system must continue serving chat requests without crashing or dropping WebSocket connections.
- **Config Precedence:** Environment variables (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`, `LANGFUSE_ENABLED`) take precedence over YAML configuration in `graph_rag_config.yaml`.
- **Zero Secrets in Git:** API keys must not be hardcoded in YAML or repository files; use environment variables or local `.env` files.
- **Test Integrity:** All existing tests and new unit tests must pass before completing any task.

---

### Task 1: Add Langfuse Dependencies to Backend

**Files:**
- Modify: `BE/requirements.txt:26`
- Modify: `BE/pyproject.toml:26`

**Interfaces:**
- Consumes: Python package registry (`pip` / `uv`)
- Produces: `langfuse>=2.0.0` library available to the `BE` virtual environment.

- [ ] **Step 1: Update requirements.txt and pyproject.toml**

Add `langfuse>=2.0.0` under the LangChain & LLM section of `BE/requirements.txt`:
```text
# LangChain, LangGraph & LLM Providers
langchain==0.3.27
langchain-core>=0.3.0
langchain-community==0.3.27
langchain-openai>=0.2.14
langchain-anthropic>=0.3.0
langchain-postgres==0.0.15
langchain-text-splitters>=0.3.0
langgraph>=0.1.0
deepagents==0.0.5
langfuse>=2.0.0
```

Add `langfuse>=2.0.0` to `dependencies` in `BE/pyproject.toml`:
```toml
dependencies = [
    "fastapi>=0.100.0",
    "uvicorn>=0.35.0",
    "websockets>=14.0",
    "python-multipart>=0.0.18",
    "pyyaml>=6.0",
    "python-dotenv>=1.0.0",
    "pydantic>=2.0.0",
    "numpy>=1.24.0",
    "sqlalchemy>=2.0.0",
    "greenlet>=3.0.0",
    "alembic>=1.13.0",
    "psycopg2-binary>=2.9.0",
    "psycopg[binary]>=3.1.0",
    "pgvector>=0.3.0",
    "boto3>=1.30.0",
    "botocore>=1.30.0",
    "langchain==0.3.27",
    "langchain-core>=0.3.0",
    "langchain-community==0.3.27",
    "langchain-openai>=0.2.14",
    "langchain-anthropic>=0.3.0",
    "langchain-postgres==0.0.15",
    "langchain-text-splitters>=0.3.0",
    "langgraph>=0.1.0",
    "deepagents==0.0.5",
    "langfuse>=2.0.0",
    "rank-bm25>=0.2.2",
    "sentence-transformers>=3.0.0",
    "flashrank>=0.2.0",
    "pymupdf>=1.24.0",
    "pypdfium2>=5.0.0",
    "pypdf>=3.0.0",
    "pytesseract>=0.3.13",
    "pillow>=10.0.0",
    "python-docx>=1.2.0",
    "python-pptx>=1.0.2",
    "unstructured>=0.10.0",
    "requests>=2.31.0",
    "httpx>=0.24.0",
]
```

- [ ] **Step 2: Install dependencies in local virtualenv using uv**

Run:
```bash
uv pip install -e BE/ --extra-index-url https://download.pytorch.org/whl/cpu langfuse
```
Verify import:
```bash
uv run python -c "import langfuse; print('Langfuse installed successfully:', langfuse.__version__)"
```
Expected: `Langfuse installed successfully: 2.x.x`

- [ ] **Step 3: Commit dependency changes**

```bash
git add BE/requirements.txt BE/pyproject.toml
git commit -m "build(backend): add langfuse dependency for observability"
```

---

### Task 2: System Configuration & Environment Variables

**Files:**
- Modify: `BE/graph_rag_config.yaml:204`
- Modify: `BE/app/config.py:125`
- Modify: `.env.docker.example:40`
- Modify: `docker-compose.yml:145`
- Modify: `docker-compose.mac.yml:78`

**Interfaces:**
- Consumes: Environment variables (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`, `LANGFUSE_ENABLED`, `LANGFUSE_RELEASE`) and YAML configuration block `langfuse:`.
- Produces: `settings.langfuse_enabled: bool`, `settings.langfuse_public_key: str`, `settings.langfuse_secret_key: str`, `settings.langfuse_host: str`, `settings.langfuse_release: str`.

- [ ] **Step 1: Add langfuse section to `BE/graph_rag_config.yaml`**

Append to `BE/graph_rag_config.yaml`:
```yaml
# -----------------------------------------------------------------------------
# Observability & Tracing (Langfuse)
# -----------------------------------------------------------------------------
langfuse:
  enabled: false
  public_key: ""
  secret_key: ""
  host: "https://cloud.langfuse.com" # Or self-hosted: "http://localhost:3000"
  release: "0.1.0"
  threads: 2
```

- [ ] **Step 2: Update `BE/app/config.py` with Langfuse settings**

In `BE/app/config.py`, in `Settings.__init__`:
```python
        # Langfuse Observability Config
        lf_dict = config_dict.get("langfuse", {})
        lf_env_enabled = os.getenv("LANGFUSE_ENABLED")
        if lf_env_enabled is not None:
            self.langfuse_enabled = _parse_bool(lf_env_enabled)
        else:
            self.langfuse_enabled = _parse_bool(lf_dict.get("enabled", False))

        self.langfuse_public_key = os.getenv("LANGFUSE_PUBLIC_KEY") or lf_dict.get("public_key") or ""
        self.langfuse_secret_key = os.getenv("LANGFUSE_SECRET_KEY") or lf_dict.get("secret_key") or ""
        self.langfuse_host = (
            os.getenv("LANGFUSE_HOST")
            or os.getenv("LANGFUSE_BASEURL")
            or lf_dict.get("host")
            or "https://cloud.langfuse.com"
        )
        self.langfuse_release = os.getenv("LANGFUSE_RELEASE") or lf_dict.get("release") or "0.1.0"
        self.langfuse_threads = int(os.getenv("LANGFUSE_THREADS") or lf_dict.get("threads") or 2)
```

Also add a helper property to `Settings`:
```python
    @property
    def is_langfuse_active(self) -> bool:
        """Return True if Langfuse is explicitly enabled and keys are present."""
        return bool(self.langfuse_enabled and self.langfuse_public_key and self.langfuse_secret_key)
```

- [ ] **Step 3: Update `.env.docker.example`**

Append to `.env.docker.example`:
```bash
# -----------------------------------------------------------------------------
# Observability & Tracing (Langfuse)
# -----------------------------------------------------------------------------
LANGFUSE_ENABLED=false
LANGFUSE_PUBLIC_KEY=pk-lf-your_public_key_here
LANGFUSE_SECRET_KEY=sk-lf-your_secret_key_here
LANGFUSE_HOST=https://cloud.langfuse.com
LANGFUSE_RELEASE=0.1.0
```

- [ ] **Step 4: Update `docker-compose.yml` and `docker-compose.mac.yml`**

Add the Langfuse environment variables under the `backend.environment` block in both files:
```yaml
      LANGFUSE_ENABLED: ${LANGFUSE_ENABLED:-false}
      LANGFUSE_PUBLIC_KEY: ${LANGFUSE_PUBLIC_KEY:-}
      LANGFUSE_SECRET_KEY: ${LANGFUSE_SECRET_KEY:-}
      LANGFUSE_HOST: ${LANGFUSE_HOST:-https://cloud.langfuse.com}
      LANGFUSE_RELEASE: ${LANGFUSE_RELEASE:-0.1.0}
```

- [ ] **Step 5: Test configuration loading with a quick command**

Run:
```bash
uv run python -c "from app.config import settings; print('Langfuse host:', settings.langfuse_host, 'Active:', settings.is_langfuse_active)"
```
Expected: `Langfuse host: https://cloud.langfuse.com Active: False`

- [ ] **Step 6: Commit config changes**

```bash
git add BE/graph_rag_config.yaml BE/app/config.py .env.docker.example docker-compose.yml docker-compose.mac.yml
git commit -m "feat(config): add langfuse configuration support and env vars"
```

---

### Task 3: Implement Langfuse Observability Service

**Files:**
- Create: `BE/app/services/langfuse_service.py`
- Test: `BE/tests/test_langfuse_service.py`

**Interfaces:**
- Produces:
  - `get_langfuse_callback_handler(session_id: Optional[str] = None, user_id: Optional[str] = None, tags: Optional[List[str]] = None, metadata: Optional[Dict[str, Any]] = None) -> Optional[CallbackHandler]`
  - `flush_langfuse() -> None`
  - `is_langfuse_enabled() -> bool`
- Consumes: `app.config.settings`, `langfuse.callback.CallbackHandler`

- [ ] **Step 1: Write the failing unit tests for LangfuseService**

Create `BE/tests/test_langfuse_service.py`:
```python
"""Tests for Langfuse observability service."""

import pytest
from unittest.mock import patch, MagicMock
from app.config import settings


def test_langfuse_disabled_by_default():
    from app.services.langfuse_service import get_langfuse_callback_handler, is_langfuse_enabled
    
    with patch.object(settings, "langfuse_enabled", False):
        assert is_langfuse_enabled() is False
        handler = get_langfuse_callback_handler(session_id="test_session")
        assert handler is None


def test_langfuse_enabled_without_keys_returns_none():
    from app.services.langfuse_service import get_langfuse_callback_handler, is_langfuse_enabled
    
    with patch.object(settings, "langfuse_enabled", True), \
         patch.object(settings, "langfuse_public_key", ""), \
         patch.object(settings, "langfuse_secret_key", ""):
        assert is_langfuse_enabled() is False
        handler = get_langfuse_callback_handler(session_id="test_session")
        assert handler is None


def test_langfuse_enabled_with_keys_creates_handler():
    from app.services.langfuse_service import get_langfuse_callback_handler, is_langfuse_enabled
    
    with patch.object(settings, "langfuse_enabled", True), \
         patch.object(settings, "langfuse_public_key", "pk-lf-test"), \
         patch.object(settings, "langfuse_secret_key", "sk-lf-test"), \
         patch.object(settings, "langfuse_host", "https://cloud.langfuse.com"), \
         patch("app.services.langfuse_service.CallbackHandler") as mock_handler_cls:
        
        mock_instance = MagicMock()
        mock_handler_cls.return_value = mock_instance
        
        assert is_langfuse_enabled() is True
        handler = get_langfuse_callback_handler(
            session_id="session-123",
            user_id="user-456",
            tags=["unit-test"],
            metadata={"test_key": "test_val"}
        )
        assert handler is not None
        mock_handler_cls.assert_called_once()
        call_kwargs = mock_handler_cls.call_args.kwargs
        assert call_kwargs["public_key"] == "pk-lf-test"
        assert call_kwargs["secret_key"] == "sk-lf-test"
        assert call_kwargs["host"] == "https://cloud.langfuse.com"
        assert call_kwargs["session_id"] == "session-123"
        assert call_kwargs["user_id"] == "user-456"
        assert "unit-test" in call_kwargs["tags"]
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```bash
uv run pytest BE/tests/test_langfuse_service.py -v
```
Expected: FAIL with `ModuleNotFoundError: No module named 'app.services.langfuse_service'`

- [ ] **Step 3: Implement `BE/app/services/langfuse_service.py`**

Create `BE/app/services/langfuse_service.py`:
```python
"""Langfuse Observability & Tracing Service.

Provides centralized management for Langfuse CallbackHandler creation,
trace tagging, session correlation, and safe flushing for LangGraph and LangChain.
"""

import logging
from typing import Any, Dict, List, Optional

from app.config import settings

logger = logging.getLogger("BE.services.langfuse_service")

# Lazy-loaded CallbackHandler class reference
_CallbackHandler = None
_callback_import_attempted = False


def _get_callback_handler_cls():
    """Lazily import CallbackHandler from langfuse to prevent overhead when disabled."""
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
        logger.warning("Langfuse package is not installed. Tracing is disabled.")
        return None
    except Exception as e:
        logger.warning(f"Failed to import Langfuse CallbackHandler: {e}")
        return None


def is_langfuse_enabled() -> bool:
    """Return True if Langfuse tracing is active and validly configured."""
    return settings.is_langfuse_active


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

    default_tags = ["graph-rag", "agentic-retrieval", settings.llm_provider]
    if tags:
        merged_tags = list(set(default_tags + tags))
    else:
        merged_tags = default_tags

    base_metadata: Dict[str, Any] = {
        "llm_model": settings.llm_model,
        "llm_provider": settings.llm_provider,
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
        from langfuse import Langfuse
        # If a global client exists or singleton can be flushed
        pass
    except Exception:
        pass
```

- [ ] **Step 4: Run test to verify it passes**

Run:
```bash
uv run pytest BE/tests/test_langfuse_service.py -v
```
Expected: PASS with 3 tests passing.

- [ ] **Step 5: Commit service implementation**

```bash
git add BE/app/services/langfuse_service.py BE/tests/test_langfuse_service.py
git commit -m "feat(observability): implement Langfuse service and callback handler factory"
```

---

### Task 4: Integrate Langfuse Tracing & Tracebacks into Chat Router

**Files:**
- Modify: `BE/app/routers/chat_router.py:127-407`
- Test: `BE/tests/test_chat_router_langfuse.py`

**Interfaces:**
- Consumes: `get_langfuse_callback_handler` and `flush_langfuse` from `app.services.langfuse_service`
- Produces: Traces for direct LLM streams, LangGraph agent workflows, tool calls (`search_documents`), and full traceback on errors sent to Langfuse.

- [ ] **Step 1: Write integration test for chat_router with Langfuse callbacks**

Create `BE/tests/test_chat_router_langfuse.py`:
```python
"""Tests verifying Langfuse callback injection into chat streaming."""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from app.schemas.chat import Message
from app.routers.chat_router import _stream_to_ws


@pytest.mark.asyncio
async def test_stream_to_ws_injects_langfuse_callback():
    mock_ws = AsyncMock()
    mock_ws.send_json = AsyncMock()

    messages = [Message(role="user", content="Hello world")]

    mock_handler = MagicMock()

    with patch("app.routers.chat_router.get_langfuse_callback_handler", return_value=mock_handler) as mock_get_handler, \
         patch("app.routers.chat_router.flush_langfuse") as mock_flush, \
         patch("app.routers.chat_router.get_cache_service") as mock_cache, \
         patch("app.routers.chat_router.get_router_service") as mock_router:

        # Cache miss
        mock_cache.return_value.get = AsyncMock(return_value=None)
        
        # Route to direct
        mock_route_res = MagicMock()
        mock_route_res.route = "direct"
        mock_route_res.reason = "conversational_intent"
        mock_router.return_value.route.return_value = mock_route_res

        # Mock LLM stream
        mock_llm = MagicMock()
        async def fake_astream(*args, **kwargs):
            chunk = MagicMock()
            chunk.content = "Hi there!"
            yield chunk

        mock_llm.astream = fake_astream
        with patch("app.services.registry.get_services") as mock_services:
            mock_services.return_value.llm = mock_llm

            await _stream_to_ws(mock_ws, messages, session_id="test_session_id")

            mock_get_handler.assert_called_once_with(
                session_id="test_session_id",
                user_id=None,
                tags=["chat_stream"],
                metadata={"num_messages": 1}
            )
            mock_flush.assert_called_once_with(mock_handler)
```

- [ ] **Step 2: Update `_stream_to_ws` and `ws_chat` in `BE/app/routers/chat_router.py`**

1. Update `_stream_to_ws` signature:
```python
async def _stream_to_ws(
    websocket: WebSocket,
    messages: List[Message],
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> None:
```

2. Inside `_stream_to_ws`, initialize Langfuse callback handler:
```python
    from app.services.langfuse_service import get_langfuse_callback_handler, flush_langfuse

    langfuse_handler = get_langfuse_callback_handler(
        session_id=session_id,
        user_id=user_id,
        tags=["chat_stream"],
        metadata={"num_messages": len(messages)},
    )
    callbacks = [langfuse_handler] if langfuse_handler else []
```

3. For Direct Routing (`route_res.route == "direct"`):
Pass `config={"callbacks": callbacks}`:
```python
    accumulated_direct = ""
    async for chunk in llm.astream(direct_msgs, config={"callbacks": callbacks}):
        ...
```

4. For Agent Graph Execution:
Pass `callbacks` in the config dictionary:
```python
    async for event in get_compiled_graph().astream_events(
        {"messages": formatted_messages},
        config={
            "recursion_limit": settings.recursion_limit,
            "callbacks": callbacks,
        },
        version="v2",
    ):
```

5. In error handling and stream completion:
Wrap the entire streaming body in `try ... finally:`:
```python
    finally:
        if langfuse_handler:
            flush_langfuse(langfuse_handler)
```

And in `except Exception as e:`:
If `langfuse_handler` exists and is active, ensure any error is captured before re-raising or returning error JSON:
```python
    except Exception as e:
        logger.error(f"Error during agent execution stream: {e}", exc_info=True)
        try:
            await websocket.send_json({"type": "error", "error": str(e)})
        except Exception:
            pass
```

6. Update `ws_chat` to extract `session_id` and `user_id` from the incoming WebSocket payload:
```python
            if msg_type == "chat":
                if streaming_task and not streaming_task.done():
                    streaming_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await streaming_task

                raw_messages = raw.get("messages", [])
                session_id = raw.get("session_id") or raw.get("conversation_id")
                user_id = raw.get("user_id")
                messages = [Message(**m) if isinstance(m, dict) else m for m in raw_messages]
                streaming_task = asyncio.create_task(
                    _stream_to_ws(websocket, messages, session_id=session_id, user_id=user_id)
                )
```

- [ ] **Step 3: Run the new test to verify it passes**

Run:
```bash
uv run pytest BE/tests/test_chat_router_langfuse.py -v
```
Expected: PASS

- [ ] **Step 4: Commit chat router changes**

```bash
git add BE/app/routers/chat_router.py BE/tests/test_chat_router_langfuse.py
git commit -m "feat(agent): inject Langfuse callbacks for trace monitoring and error traceback"
```

---

### Task 5: Pass Session ID from Frontend over WebSocket

**Files:**
- Modify: `FE/src/App.tsx:565-576`

**Interfaces:**
- Consumes: `sessionToUse.id` from `FE/src/App.tsx`
- Produces: `session_id` field in the outgoing JSON payload over WebSocket.

- [ ] **Step 1: Update WebSocket chat payload in `FE/src/App.tsx`**

In `FE/src/App.tsx`, around line 566:
```typescript
    wsRef.current!.send(JSON.stringify({
      type: 'chat',
      session_id: sessionToUse.id,
      messages: updatedMessages.map((m) => ({ role: m.role, content: m.content })),
      config: {
        systemInstruction: config.systemInstruction,
        temperature: config.temperature,
        topP: config.topP,
        topK: config.topK,
      },
    }));
```

- [ ] **Step 2: Verify Frontend TypeScript compiles cleanly**

Run:
```bash
cd FE && npm run build
```
Expected: Build succeeds with 0 errors.

- [ ] **Step 3: Commit frontend changes**

```bash
git add FE/src/App.tsx
git commit -m "feat(fe): send session_id in chat WebSocket payload for Langfuse grouping"
```

---

### Task 6: Documentation and Verification Guide

**Files:**
- Modify: `CLAUDE.md`
- Create: `docs/langfuse_setup.md`

**Interfaces:**
- Produces: Clear setup instructions for developers configuring Langfuse Cloud or Self-hosted Langfuse.

- [ ] **Step 1: Create `docs/langfuse_setup.md`**

Write `docs/langfuse_setup.md` detailing:
1. Setting up Langfuse Cloud (`https://cloud.langfuse.com`): creating a project, obtaining Public & Secret keys.
2. Setting up Self-hosted Langfuse via Docker Compose (using the official `langfuse/langfuse:2` container).
3. Configuring `.env`:
   ```bash
   LANGFUSE_ENABLED=true
   LANGFUSE_PUBLIC_KEY=pk-lf-...
   LANGFUSE_SECRET_KEY=sk-lf-...
   LANGFUSE_HOST=https://cloud.langfuse.com
   ```
4. Observing Traces: viewing the LangGraph execution tree, tool inputs/outputs (`search_documents`), token consumption, and error tracebacks.

- [ ] **Step 2: Update `CLAUDE.md`**

Add Langfuse to the Architecture and Configuration sections of `CLAUDE.md` as required by rule `.agents/rules/update-docs.md`.

- [ ] **Step 3: Run full backend test suite to verify no regressions**

Run:
```bash
uv run pytest BE/tests/ -v
```
Expected: All tests pass.

- [ ] **Step 4: Commit documentation**

```bash
git add docs/langfuse_setup.md CLAUDE.md
git commit -m "docs: add Langfuse monitoring and traceback setup guide"
```
