# Langfuse Agent & Subagent Observability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate Langfuse end-to-end observability (distributed tracing, latency tracking, token usage, tool executions, and exception tracebacks) into both the Main Agent and all Subagents (both `deepagents` subagents and `llm-utils-subagent` components) with session correlation, subagent tagging, and zero performance impact on failure.

**Architecture:**
1. **Central Observability Service (`BE/app/services/langfuse_service.py`)**: Encapsulates `CallbackHandler` from `langfuse.langchain`, providing request-scoped handler factories, graceful degradation when disabled/unconfigured, and thread-safe event flushing.
2. **Configuration Layer (`BE/app/config.py` & `BE/graph_rag_config.yaml`)**: Supports environment variables (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`, `LANGFUSE_ENABLED`) with YAML fallbacks and Docker Compose integration.
3. **Main Agent & Direct Route Tracing (`BE/app/routers/chat_router.py`)**: Injects Langfuse callbacks into both the direct chat LLM streaming and the LangGraph Deep Agent retrieval workflow (`astream_events`), linking multi-turn conversations via WebSocket `session_id`.
4. **DeepAgent Subagent Propagation (`BE/app/agent/graph.py`)**: Intercepts the multi-agent delegation tool (`task`) to inject LangChain's `RunnableConfig` (with active callbacks, subagent metadata, and subagent tags) so that subagent runs (e.g. `document_analyst`) nest seamlessly beneath the parent trace.
5. **Pluggable Subagent Framework Tracing (`llm-utils-subagent`)**: Updates `SubagentTool` in `tool_wrapper.py` to accept `run_manager: AsyncCallbackManagerForToolRun` and cascade child callbacks to `_run_simple`, `_run_react`, and `_run_graph`.
6. **Frontend Integration (`FE/src/App.tsx`)**: Transmits `session_id` over the chat WebSocket to group user turns into coherent session timelines in the Langfuse dashboard.

**Tech Stack:**
- Python 3.11+, Langfuse Python SDK (`langfuse>=2.0.0`)
- LangChain Core (`langchain-core>=0.3.0`), LangGraph (`langgraph>=0.1.0`), DeepAgents (`deepagents==0.0.5`)
- FastAPI, WebSockets
- React 19, TypeScript 5.8 (FE)
- Docker & Docker Compose

**Spec:** `docs/superpowers/plans/2026-11-04-langfuse-agent-and-subagent-observability.md`

## Global Constraints

- **Non-blocking / Graceful Degradation:** If Langfuse credentials are missing, invalid, or the Langfuse server is unreachable, the system must continue serving chat and subagent requests without throwing unhandled exceptions or disconnecting WebSockets.
- **Config Precedence:** Environment variables (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`, `LANGFUSE_ENABLED`) take precedence over values in `graph_rag_config.yaml`.
- **Zero Secrets in Git:** API keys must never be hardcoded in YAML or repository files; use `.env` files or environment variables.
- **Strict Hierarchy Preservation:** Subagents must appear as child spans under the parent agent invocation in Langfuse, preserving prompt details, token usage, tool executions, and subagent tags (`subagent:<name>`).
- **Test Integrity:** All tasks end with independently passing tests before committing.

---

### Task 1: Backend Dependencies & Environment Setup

**Files:**
- Modify: `BE/requirements.txt:26-36`
- Modify: `BE/pyproject.toml:6,25-35`

**Interfaces:**
- Consumes: Python package registry (`pip` / `uv`)
- Produces: `langfuse>=2.0.0` available in the backend environment, with `requires-python = ">=3.11"` to ensure compatibility with `deepagents`.

- [ ] **Step 1: Update requirements.txt and pyproject.toml**

In `BE/requirements.txt`, add `langfuse>=2.0.0`:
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

In `BE/pyproject.toml`, adjust `requires-python` to `>=3.11` and add `langfuse>=2.0.0`:
```toml
requires-python = ">=3.11"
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

- [ ] **Step 2: Verify installation of langfuse**

Run:
```bash
uv pip install -e BE/ langfuse
uv run python -c "import langfuse; print('Langfuse installed successfully:', langfuse.__version__)"
```
Expected output:
`Langfuse installed successfully: <version>`

- [ ] **Step 3: Commit dependency changes**

```bash
git add BE/requirements.txt BE/pyproject.toml
git commit -m "build(backend): add langfuse dependency and bump python floor to 3.11"
```

---

### Task 2: System Configuration & Environment Variables

**Files:**
- Modify: `BE/graph_rag_config.yaml:200-212`
- Modify: `BE/app/config.py:120-180`
- Modify: `.env.docker.example`
- Modify: `docker-compose.yml`
- Modify: `docker-compose.mac.yml`

**Interfaces:**
- Consumes: Environment variables (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`, `LANGFUSE_ENABLED`, `LANGFUSE_RELEASE`, `LANGFUSE_ENVIRONMENT`) and YAML `langfuse:`.
- Produces: `settings.langfuse_enabled: bool`, `settings.langfuse_public_key: str`, `settings.langfuse_secret_key: str`, `settings.langfuse_host: str`, `settings.langfuse_release: str`, `settings.is_langfuse_active: bool`.

- [ ] **Step 1: Add langfuse configuration block to `BE/graph_rag_config.yaml`**

Append to `BE/graph_rag_config.yaml`:
```yaml
# -----------------------------------------------------------------------------
# Observability & Tracing (Langfuse)
# -----------------------------------------------------------------------------
langfuse:
  enabled: false
  public_key: ""
  secret_key: ""
  host: "https://cloud.langfuse.com" # Or self-hosted endpoint
  release: "0.1.0"
  environment: "development"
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
            or os.getenv("LANGFUSE_BASE_URL")
            or os.getenv("LANGFUSE_BASEURL")
            or lf_dict.get("host")
            or "https://cloud.langfuse.com"
        )
        self.langfuse_release = os.getenv("LANGFUSE_RELEASE") or lf_dict.get("release") or "0.1.0"
        self.langfuse_environment = os.getenv("LANGFUSE_ENVIRONMENT") or lf_dict.get("environment") or "development"
```

Add property `is_langfuse_active` to `Settings`:
```python
    @property
    def is_langfuse_active(self) -> bool:
        """Return True if Langfuse is explicitly enabled and keys are present."""
        return bool(self.langfuse_enabled and self.langfuse_public_key and self.langfuse_secret_key)
```

- [ ] **Step 3: Update `.env.docker.example`, `docker-compose.yml`, and `docker-compose.mac.yml`**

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
LANGFUSE_ENVIRONMENT=development
```

Add the environment variables to `docker-compose.yml` and `docker-compose.mac.yml` under `backend.environment`:
```yaml
      LANGFUSE_ENABLED: ${LANGFUSE_ENABLED:-false}
      LANGFUSE_PUBLIC_KEY: ${LANGFUSE_PUBLIC_KEY:-}
      LANGFUSE_SECRET_KEY: ${LANGFUSE_SECRET_KEY:-}
      LANGFUSE_HOST: ${LANGFUSE_HOST:-https://cloud.langfuse.com}
      LANGFUSE_RELEASE: ${LANGFUSE_RELEASE:-0.1.0}
      LANGFUSE_ENVIRONMENT: ${LANGFUSE_ENVIRONMENT:-development}
```

- [ ] **Step 4: Verify config properties load correctly**

Run:
```bash
uv run python -c "from app.config import settings; print('Langfuse Host:', settings.langfuse_host, '| Active:', settings.is_langfuse_active)"
```
Expected output:
`Langfuse Host: https://cloud.langfuse.com | Active: False`

- [ ] **Step 5: Commit config changes**

```bash
git add BE/graph_rag_config.yaml BE/app/config.py .env.docker.example docker-compose.yml docker-compose.mac.yml
git commit -m "feat(config): add langfuse configuration and environment variables"
```

---

### Task 3: Langfuse Observability Service

**Files:**
- Create: `BE/app/services/langfuse_service.py`
- Create: `BE/tests/test_langfuse_service.py`

**Interfaces:**
- Produces:
  - `get_langfuse_callback_handler(session_id: Optional[str] = None, user_id: Optional[str] = None, tags: Optional[List[str]] = None, metadata: Optional[Dict[str, Any]] = None) -> Optional[CallbackHandler]`
  - `flush_langfuse(handler: Optional[Any] = None) -> None`
  - `is_langfuse_enabled() -> bool`
- Consumes: `app.config.settings`, `langfuse.langchain.CallbackHandler`

- [ ] **Step 1: Write failing unit tests for LangfuseService**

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
         patch("app.services.langfuse_service._get_callback_handler_cls") as mock_get_cls:

        mock_handler_cls = MagicMock()
        mock_instance = MagicMock()
        mock_handler_cls.return_value = mock_instance
        mock_get_cls.return_value = mock_handler_cls

        assert is_langfuse_enabled() is True
        handler = get_langfuse_callback_handler(
            session_id="session-123",
            user_id="user-456",
            tags=["unit-test"],
            metadata={"custom_key": "val"},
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
        assert call_kwargs["metadata"]["custom_key"] == "val"
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```bash
uv run pytest BE/tests/test_langfuse_service.py -v
```
Expected output:
`FAIL with ModuleNotFoundError: No module named 'app.services.langfuse_service'`

- [ ] **Step 3: Implement `BE/app/services/langfuse_service.py`**

Create `BE/app/services/langfuse_service.py`:
```python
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


def _get_callback_handler_cls():
    """Lazily import CallbackHandler to prevent startup overhead when disabled."""
    global _CallbackHandler, _callback_import_attempted
    if _CallbackHandler is not None:
        return _CallbackHandler
    if _callback_import_attempted:
        return None

    _callback_import_attempted = True
    try:
        try:
            from langfuse.langchain import CallbackHandler
            _CallbackHandler = CallbackHandler
            return _CallbackHandler
        except ImportError:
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
        from langfuse import get_client
        client = get_client()
        if client and hasattr(client, "flush") and callable(client.flush):
            client.flush()
    except Exception:
        pass
```

- [ ] **Step 4: Run test to verify it passes**

Run:
```bash
uv run pytest BE/tests/test_langfuse_service.py -v
```
Expected output:
`3 passed in 0.05s`

- [ ] **Step 5: Commit LangfuseService**

```bash
git add BE/app/services/langfuse_service.py BE/tests/test_langfuse_service.py
git commit -m "feat(observability): implement Langfuse observability service and factory"
```

---

### Task 4: Main Agent & Direct Route Tracing in Chat Router

**Files:**
- Modify: `BE/app/routers/chat_router.py:127-407`
- Create: `BE/tests/test_chat_router_langfuse.py`

**Interfaces:**
- Consumes: `get_langfuse_callback_handler` and `flush_langfuse` from `app.services.langfuse_service`
- Produces: Distributed traces for direct LLM streams, LangGraph coordinator workflows, tool calls (`search_documents`), and full traceback on errors sent to Langfuse.

- [ ] **Step 1: Write integration test for chat_router with Langfuse callbacks**

Create `BE/tests/test_chat_router_langfuse.py`:
```python
"""Tests verifying Langfuse callback injection into chat streaming."""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from app.schemas.chat import Message
from app.routers.chat_router import _stream_to_ws


@pytest.mark.asyncio
async def test_stream_to_ws_injects_langfuse_callback_direct_route():
    mock_ws = AsyncMock()
    mock_ws.send_json = AsyncMock()

    messages = [Message(role="user", content="Hello world")]
    mock_handler = MagicMock()

    with patch("app.routers.chat_router.get_langfuse_callback_handler", return_value=mock_handler) as mock_get_handler, \
         patch("app.routers.chat_router.flush_langfuse") as mock_flush, \
         patch("app.services.cache_service.get_cache_service") as mock_cache_fn, \
         patch("app.services.router_service.get_router_service") as mock_router_fn:

        mock_cache = MagicMock()
        mock_cache.get = AsyncMock(return_value=None)
        mock_cache_fn.return_value = mock_cache

        mock_router = MagicMock()
        mock_route_res = MagicMock()
        mock_route_res.route = "direct"
        mock_route_res.reason = "greeting"
        mock_router.route.return_value = mock_route_res
        mock_router_fn.return_value = mock_router

        mock_llm = MagicMock()
        async def fake_astream(*args, **kwargs):
            chunk = MagicMock()
            chunk.content = "Hi there!"
            yield chunk

        mock_llm.astream = fake_astream
        with patch("app.services.registry.get_services") as mock_services:
            mock_services.return_value.llm = mock_llm

            await _stream_to_ws(mock_ws, messages, session_id="test_session_id", user_id="user_1")

            mock_get_handler.assert_called_once_with(
                session_id="test_session_id",
                user_id="user_1",
                tags=["chat_stream"],
                metadata={"num_messages": 1},
            )
            mock_flush.assert_called_once_with(mock_handler)
```

- [ ] **Step 2: Update `_stream_to_ws` and `ws_chat` in `BE/app/routers/chat_router.py`**

In `BE/app/routers/chat_router.py`:
1. Update `_stream_to_ws` definition:
```python
async def _stream_to_ws(
    websocket: WebSocket,
    messages: List[Message],
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> None:
```
2. Initialize Langfuse callback handler at start of `_stream_to_ws`:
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
3. Pass `config={"callbacks": callbacks}` in direct routing:
```python
                accumulated_direct = ""
                async for chunk in llm.astream(direct_msgs, config={"callbacks": callbacks}):
```
4. Pass `callbacks` in agent graph streaming:
```python
        async for event in get_compiled_graph().astream_events(
            {"messages": formatted_messages},
            config={
                "recursion_limit": settings.recursion_limit,
                "callbacks": callbacks,
                "metadata": {
                    "session_id": session_id,
                    "agent_role": "coordinator",
                },
                "run_name": "MainAgent",
            },
            version="v2",
        ):
```
5. Wrap execution with `try ... finally:` to flush events:
```python
    finally:
        if langfuse_handler:
            flush_langfuse(langfuse_handler)
```
6. Update `ws_chat` to extract `session_id` and `user_id` from client message:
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

- [ ] **Step 3: Run pytest to verify chat_router integration**

Run:
```bash
uv run pytest BE/tests/test_chat_router_langfuse.py -v
```
Expected output:
`1 passed in 0.12s`

- [ ] **Step 4: Commit chat_router tracing changes**

```bash
git add BE/app/routers/chat_router.py BE/tests/test_chat_router_langfuse.py
git commit -m "feat(agent): inject Langfuse callbacks into direct stream and agent graph"
```

---

### Task 5: DeepAgent Subagent Callback & Context Propagation

**Files:**
- Modify: `BE/app/agent/graph.py:27-118`
- Create: `BE/tests/test_subagent_deepagent_tracing.py`

**Interfaces:**
- Consumes: `RunnableConfig` from `langchain_core.runnables`, `deepagents.sub_agent._create_task_tool`
- Produces: Fully traced subagent invocations (`task` delegation) with child spans, subagent tags (`subagent:<name>`), and inherited Langfuse session context.

- [ ] **Step 1: Write unit test for DeepAgent subagent context propagation**

Create `BE/tests/test_subagent_deepagent_tracing.py`:
```python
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
            "description": "Analyze document chunks",
            "subagent_type": "document_analyst",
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

    # Check return command
    assert isinstance(result, ToolMessage) or hasattr(result, "content") or hasattr(result, "messages")
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```bash
uv run pytest BE/tests/test_subagent_deepagent_tracing.py -v
```
Expected output:
`FAIL with ImportError: cannot import name 'create_traced_task_tool'`

- [ ] **Step 3: Implement `create_traced_task_tool` in `BE/app/agent/graph.py`**

In `BE/app/agent/graph.py`:
1. Define `create_traced_task_tool`:
```python
import copy
from typing import Annotated, Any, Dict, List
from langchain_core.tools import tool, InjectedToolCallId, BaseTool
from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.prebuilt import InjectedState
from langgraph.types import Command
from deepagents.prompts import TASK_DESCRIPTION_PREFIX, TASK_DESCRIPTION_SUFFIX
from deepagents.state import DeepAgentState


def create_traced_task_tool(agents: Dict[str, Any], other_agents_string: List[str]) -> BaseTool:
    """Creates a subagent delegation tool that explicitly propagates RunnableConfig and Langfuse callbacks."""

    @tool(
        description=TASK_DESCRIPTION_PREFIX.format(other_agents=other_agents_string)
        + TASK_DESCRIPTION_SUFFIX
    )
    async def task(
        description: str,
        subagent_type: str,
        state: Annotated[DeepAgentState, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
        config: RunnableConfig,
    ):
        if subagent_type not in agents:
            return f"Error: invoked agent of type {subagent_type}, the only allowed types are {[f'`{k}`' for k in agents]}"

        sub_agent = agents[subagent_type]

        # Clone config and enrich with subagent tracing metadata
        sub_config: RunnableConfig = copy.deepcopy(config) if config else {}
        sub_metadata = sub_config.setdefault("metadata", {})
        sub_metadata["subagent_name"] = subagent_type
        sub_metadata["subagent_role"] = "subagent"
        sub_tags = list(sub_config.setdefault("tags", []))
        if f"subagent:{subagent_type}" not in sub_tags:
            sub_tags.append(f"subagent:{subagent_type}")
        sub_config["tags"] = sub_tags
        sub_config["run_name"] = f"Subagent:{subagent_type}"

        # Execute subagent with ephemeral single-turn state and propagated callbacks
        sub_state = dict(state)
        sub_state["messages"] = [{"role": "user", "content": description}]
        result = await sub_agent.ainvoke(sub_state, config=sub_config)

        final_content = result["messages"][-1].content if result.get("messages") else "Subagent completed."
        return Command(
            update={
                "files": result.get("files", {}),
                "messages": [
                    ToolMessage(
                        final_content, tool_call_id=tool_call_id
                    )
                ],
            }
        )

    return task
```

2. Patch `deepagents.sub_agent._create_task_tool` and `deepagents.graph._create_task_tool` in `_build_graph()`:
```python
    import deepagents.sub_agent
    import deepagents.graph

    def _traced_create_task_tool(tools, instructions, subagents, model, state_schema):
        agents = deepagents.sub_agent._get_agents(tools, instructions, subagents, model, state_schema)
        other_agents_string = deepagents.sub_agent._get_subagent_description(subagents)
        return create_traced_task_tool(agents, other_agents_string)

    deepagents.sub_agent._create_task_tool = _traced_create_task_tool
    deepagents.graph._create_task_tool = _traced_create_task_tool
```

- [ ] **Step 4: Run test to verify it passes**

Run:
```bash
uv run pytest BE/tests/test_subagent_deepagent_tracing.py -v
```
Expected output:
`1 passed in 0.15s`

- [ ] **Step 5: Commit DeepAgent subagent tracing**

```bash
git add BE/app/agent/graph.py BE/tests/test_subagent_deepagent_tracing.py
git commit -m "feat(agent): propagate Langfuse callbacks and tags to DeepAgent subagents"
```

---

### Task 6: Monorepo Subagent Framework Callback Propagation (`llm-utils-subagent`)

**Files:**
- Modify: `RAG_package/packages/llm-utils-subagent/src/llm_utils_subagent/tool_wrapper.py:121-253`
- Create: `RAG_package/packages/llm-utils-subagent/tests/test_subagent_callbacks.py`

**Interfaces:**
- Consumes: `AsyncCallbackManagerForToolRun`, `CallbackManagerForToolRun` from `langchain_core.callbacks.manager`
- Produces: Automatic child callback propagation in `SubagentTool` across Simple, ReAct, and Graph subagent modes.

- [ ] **Step 1: Write unit tests for `SubagentTool` callback propagation**

Create `RAG_package/packages/llm-utils-subagent/tests/test_subagent_callbacks.py`:
```python
"""Tests ensuring SubagentTool propagates callbacks to child LLM, ReAct agent, or Graph."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from langchain_core.messages import AIMessage
from llm_utils_subagent.tool_wrapper import SubagentTool


@pytest.mark.asyncio
async def test_subagent_simple_mode_propagates_callbacks():
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="Simple subagent response"))

    tool = SubagentTool(
        name="simple_sub",
        description="Simple test subagent",
        system_prompt="Test persona",
        llm=mock_llm,
        mode="simple",
    )

    mock_run_manager = MagicMock()
    mock_child_callbacks = MagicMock()
    mock_run_manager.get_child.return_value = mock_child_callbacks

    result = await tool._arun(query="Analyze query", run_manager=mock_run_manager)

    assert result == "Simple subagent response"
    mock_llm.ainvoke.assert_called_once()
    _, call_kwargs = mock_llm.ainvoke.call_args
    passed_config = call_kwargs.get("config", {})
    assert passed_config.get("callbacks") == mock_child_callbacks
    assert "subagent:simple_sub" in passed_config.get("tags", [])


@pytest.mark.asyncio
async def test_subagent_react_mode_propagates_callbacks():
    mock_llm = MagicMock()
    tool = SubagentTool(
        name="react_sub",
        description="ReAct test subagent",
        system_prompt="Test persona",
        llm=mock_llm,
        mode="react",
        tools=[MagicMock()],
    )

    mock_run_manager = MagicMock()
    mock_child_callbacks = MagicMock()
    mock_run_manager.get_child.return_value = mock_child_callbacks

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={
        "messages": [AIMessage(content="ReAct subagent result")]
    })

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("langgraph.prebuilt.create_react_agent", lambda *args, **kwargs: mock_agent)
        result = await tool._arun(query="Run task", run_manager=mock_run_manager)

    assert result == "ReAct subagent result"
    mock_agent.ainvoke.assert_called_once()
    _, call_kwargs = mock_agent.ainvoke.call_args
    passed_config = call_kwargs.get("config", {})
    assert passed_config.get("callbacks") == mock_child_callbacks
    assert "subagent:react_sub" in passed_config.get("tags", [])
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```bash
uv run pytest RAG_package/packages/llm-utils-subagent/tests/test_subagent_callbacks.py -v
```
Expected output:
`FAIL` (callbacks not passed)

- [ ] **Step 3: Update `SubagentTool` in `tool_wrapper.py`**

In `RAG_package/packages/llm-utils-subagent/src/llm_utils_subagent/tool_wrapper.py`:
1. Add imports:
```python
from langchain_core.callbacks.manager import (
    AsyncCallbackManagerForToolRun,
    CallbackManagerForToolRun,
)
```
2. Update `_arun`:
```python
    async def _arun(
        self,
        query: str,
        context: str = "",
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
        **kwargs: Any,
    ) -> str:
        """Execute the subagent with a fresh, ephemeral state and propagated callbacks."""
        child_callbacks = run_manager.get_child() if run_manager else None

        # 1. Build fresh messages
        messages: list = []
        if self._system_prompt:
            messages.append(SystemMessage(content=self._system_prompt))
        messages.extend(self._extra_messages)

        user_content = query
        if context:
            user_content = f"{query}\n\n## Additional Context\n{context}"
        messages.append(HumanMessage(content=user_content))

        # 2. Execute based on mode with child callbacks
        if self._mode == "graph":
            result_text = await self._run_graph(messages, query, context, callbacks=child_callbacks, **kwargs)
        elif self._mode == "react" and self._tools:
            result_text = await self._run_react(messages, callbacks=child_callbacks)
        else:
            result_text = await self._run_simple(messages, callbacks=child_callbacks)

        # 3. Optional post-processing
        if self._output_parser:
            try:
                result_text = self._output_parser(result_text)
            except Exception as e:
                logger.warning(f"Subagent '{self.name}' output_parser failed: {e}")

        logger.debug(f"Subagent '{self.name}' completed ({self._mode} mode)")
        return result_text
```
3. Update `_run`:
```python
    def _run(
        self,
        query: str,
        context: str = "",
        run_manager: Optional[CallbackManagerForToolRun] = None,
        **kwargs: Any,
    ) -> str:
        """Synchronous fallback — runs the async version with run_manager in a new loop."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, self._arun(query, context, run_manager=None, **kwargs)).result()
        return asyncio.run(self._arun(query, context, run_manager=None, **kwargs))
```
4. Update `_run_simple`, `_run_react`, `_run_graph`:
```python
    async def _run_simple(self, messages: list, callbacks: Optional[Any] = None) -> str:
        """Direct LLM call with child callbacks."""
        if not self._llm:
            raise ValueError(f"Subagent '{self.name}': LLM is required for simple mode")
        config: Dict[str, Any] = {
            "tags": [f"subagent:{self.name}"],
            "metadata": {"subagent_name": self.name, "subagent_mode": "simple"},
            "run_name": f"Subagent:{self.name}",
        }
        if callbacks:
            config["callbacks"] = callbacks
        response = await self._llm.ainvoke(messages, config=config)
        return str(response.content)

    async def _run_react(self, messages: list, callbacks: Optional[Any] = None) -> str:
        """ReAct agent loop with tools and child callbacks."""
        if not self._llm:
            raise ValueError(f"Subagent '{self.name}': LLM is required for react mode")

        try:
            from langchain.agents import create_agent
            agent = create_agent(self._llm, tools=self._tools)
        except ImportError:
            from langgraph.prebuilt import create_react_agent
            agent = create_react_agent(self._llm, tools=self._tools)

        config: Dict[str, Any] = {
            "recursion_limit": 100,
            "tags": [f"subagent:{self.name}"],
            "metadata": {"subagent_name": self.name, "subagent_mode": "react"},
            "run_name": f"Subagent:{self.name}",
        }
        if callbacks:
            config["callbacks"] = callbacks

        result = await agent.ainvoke({"messages": messages}, config=config)
        return self._extract_result(result)

    async def _run_graph(
        self,
        messages: list,
        query: str,
        context: str = "",
        callbacks: Optional[Any] = None,
        **kwargs: Any,
    ) -> str:
        """Execute a custom LangGraph StateGraph with child callbacks."""
        graph = None
        if self._graph_builder:
            graph = self._graph_builder(
                query=query,
                context=context,
                llm=self._llm,
                tools=self._tools,
                messages=messages,
                **kwargs,
            )
            if hasattr(graph, "compile"):
                graph = graph.compile()
        elif self._compiled_graph:
            graph = self._compiled_graph

        if graph is None:
            raise ValueError(
                f"Subagent '{self.name}': graph mode requires either 'compiled_graph' or 'graph_builder'"
            )

        config: Dict[str, Any] = {
            "recursion_limit": 100,
            "tags": [f"subagent:{self.name}"],
            "metadata": {"subagent_name": self.name, "subagent_mode": "graph"},
            "run_name": f"Subagent:{self.name}",
        }
        if callbacks:
            config["callbacks"] = callbacks

        result = await graph.ainvoke({"messages": messages}, config=config)
        return self._extract_result(result)
```

- [ ] **Step 4: Run unit tests to verify they pass**

Run:
```bash
uv run pytest RAG_package/packages/llm-utils-subagent/tests/test_subagent_callbacks.py -v
```
Expected output:
`2 passed in 0.10s`

- [ ] **Step 5: Commit monorepo subagent changes**

```bash
git add RAG_package/packages/llm-utils-subagent/src/llm_utils_subagent/tool_wrapper.py RAG_package/packages/llm-utils-subagent/tests/test_subagent_callbacks.py
git commit -m "feat(subagent): propagate LangChain/Langfuse callbacks to SubagentTool"
```

---

### Task 7: Frontend Session ID Propagation

**Files:**
- Modify: `FE/src/App.tsx:565-576`

**Interfaces:**
- Consumes: `sessionToUse.id` from `FE/src/App.tsx`
- Produces: `session_id` field in the outgoing WebSocket payload.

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
Expected output:
`vite build completed successfully` (0 errors)

- [ ] **Step 3: Commit frontend changes**

```bash
git add FE/src/App.tsx
git commit -m "feat(fe): send session_id in WebSocket payload for Langfuse session grouping"
```

---

### Task 8: End-to-End Verification & Documentation Guide

**Files:**
- Create: `BE/tests/test_e2e_agent_subagent_tracing.py`
- Create: `docs/langfuse_agent_subagent_guide.md`
- Modify: `CLAUDE.md`

**Interfaces:**
- Produces: Verified E2E test covering Main Agent -> Tool Call -> Subagent execution hierarchy and comprehensive developer documentation.

- [ ] **Step 1: Write E2E test verifying full hierarchy tracing**

Create `BE/tests/test_e2e_agent_subagent_tracing.py`:
```python
"""End-to-end test verifying Main Agent -> Subagent trace propagation."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent


@pytest.mark.asyncio
async def test_agent_and_subagent_hierarchy():
    # 1. Define subagent
    mock_sub_llm = MagicMock()
    mock_sub_llm.ainvoke = AsyncMock(return_value=AIMessage(content="Subagent synthesis: 42"))
    subagent = create_react_agent(mock_sub_llm, tools=[])

    # 2. Define delegation tool that propagates config
    @tool
    async def delegate_to_analyst(query: str, config: MagicMock) -> str:
        """Delegates task to document analyst subagent."""
        sub_cfg = dict(config)
        sub_cfg.setdefault("tags", []).append("subagent:document_analyst")
        res = await subagent.ainvoke({"messages": [HumanMessage(content=query)]}, config=sub_cfg)
        return res["messages"][-1].content

    # 3. Main agent calling delegation tool
    mock_main_llm = MagicMock()
    mock_main_llm.ainvoke = AsyncMock(return_value=AIMessage(
        content="",
        tool_calls=[{"name": "delegate_to_analyst", "args": {"query": "Find facts"}, "id": "tc_1"}]
    ))
    coordinator = create_react_agent(mock_main_llm, tools=[delegate_to_analyst])

    # 4. Invoke with root callback
    mock_callback = MagicMock()
    root_config = {
        "callbacks": [mock_callback],
        "metadata": {"session_id": "session_root"},
        "tags": ["main_agent"],
    }

    await coordinator.ainvoke({"messages": [HumanMessage(content="Start")]}, config=root_config)

    # 5. Verify subagent received the callback and tags
    assert mock_sub_llm.ainvoke.called
    called_sub_config = mock_sub_llm.ainvoke.call_args[1].get("config", {})
    assert mock_callback in called_sub_config.get("callbacks", [])
    assert "subagent:document_analyst" in called_sub_config.get("tags", [])
```

- [ ] **Step 2: Run all tests in the test suite**

Run:
```bash
uv run pytest BE/tests/ -v
```
Expected output:
All tests pass.

- [ ] **Step 3: Create `docs/langfuse_agent_subagent_guide.md`**

Write `docs/langfuse_agent_subagent_guide.md` covering:
1. Setting up Langfuse Cloud (`https://cloud.langfuse.com`) vs. Self-hosted Docker container.
2. Configuring `.env`:
   ```bash
   LANGFUSE_ENABLED=true
   LANGFUSE_PUBLIC_KEY=pk-lf-...
   LANGFUSE_SECRET_KEY=sk-lf-...
   LANGFUSE_HOST=https://cloud.langfuse.com
   ```
3. Tracing Dashboard Walkthrough:
   - Root trace: Main Agent session.
   - Child span: `search_documents` retrieval tool with query arguments and latency.
   - Child span: `task` subagent tool with nested subagent reasoning loop (`document_analyst`), token breakdown, and prompts.
   - Filtering by tag: `subagent:document_analyst` to isolate subagent performance.

- [ ] **Step 4: Update `CLAUDE.md`**

Update `CLAUDE.md` to document the Langfuse observability architecture, configuration options, and subagent tracing mechanics in accordance with `.agents/rules/update-docs.md`.

- [ ] **Step 5: Commit documentation and E2E test**

```bash
git add BE/tests/test_e2e_agent_subagent_tracing.py docs/langfuse_agent_subagent_guide.md CLAUDE.md
git commit -m "docs: add comprehensive Langfuse agent and subagent observability guide and tests"
```
