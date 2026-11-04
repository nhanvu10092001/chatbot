# Langfuse Observability & Distributed Tracing Guide (Agent & Subagents)

This document provides a comprehensive guide for configuring and observing both the **Main Agent** and all **Subagents** using [Langfuse](https://langfuse.com/).

---

## 1. Overview & Architecture

The application implements full distributed tracing for multi-turn conversations and multi-agent workflows:

```
[WebSocket Client (React FE)]
       │ (session_id)
       ▼
[FastAPI /ws/chat Router] ──▶ get_langfuse_callback_handler()
       │                      (Root Trace with session_id, tags, user metadata)
       ├─────────────────────────────────┐
       ▼                                 ▼
[Direct LLM Streaming]          [Main Coordinator Agent (LangGraph)]
(Direct conversational replies)   (astream_events with callbacks)
                                         │
                        ┌────────────────┴────────────────┐
                        ▼                                 ▼
               [Retrieval Tools]                 [Subagent Delegation]
              (search_documents)             (DeepAgent `task` tool &
               Child Span: query,             `SubagentTool` in llm-utils)
               latency, citations                         │
                                                          ▼
                                            [Traced Subagent Invocation]
                                            - Injected `RunnableConfig`
                                            - Child Spans under root trace
                                            - Tags: `subagent:document_analyst`
                                            - Internal ReAct loop & tools
```

### Key Features
- **Hierarchical Traces**: Subagents are executed with inherited `RunnableConfig` and callbacks, meaning all subagent thoughts, prompts, tool calls, and token usages are rendered as nested spans directly under the coordinator trace.
- **Session Grouping**: Multi-turn dialogs are tagged with `session_id`, enabling full conversational timeline inspection in the Langfuse UI.
- **Subagent Tagging**: Subagent runs automatically receive tags (e.g. `subagent:document_analyst`), enabling quick filtering in the dashboard.
- **Graceful Degradation**: If Langfuse credentials are missing or the server is down, the system continues serving chat without interruption.

---

## 2. Configuration & Setup

### Option A: Langfuse Cloud (Recommended)
1. Sign up or log in at [cloud.langfuse.com](https://cloud.langfuse.com).
2. Create a new project (e.g. `chatbot-rag`).
3. Under **Project Settings** $\rightarrow$ **API Keys**, generate a new API key pair (`pk-lf-...`, `sk-lf-...`).
4. Set the credentials in your local `.env` or Docker environment:
   ```bash
   LANGFUSE_ENABLED=true
   LANGFUSE_PUBLIC_KEY=pk-lf-your_public_key_here
   LANGFUSE_SECRET_KEY=sk-lf-your_secret_key_here
   LANGFUSE_HOST=https://cloud.langfuse.com
   LANGFUSE_RELEASE=0.1.0
   LANGFUSE_ENVIRONMENT=development
   ```

### Option B: Self-Hosted Langfuse via Docker Compose (Built-in)
The project comes with Langfuse v2 pre-configured in `docker-compose.yml` and `docker-compose.mac.yml`:
1. **Start the Stack** (or start only databases + Langfuse):
   ```bash
   # Run full stack including Langfuse:
   docker compose up -d

   # Or run infrastructure only (Postgres, MinIO, Langfuse):
   docker compose up postgres minio langfuse -d
   ```
2. **Access the Web Dashboard**:
   - URL: **`http://localhost:3001`** (port 3000 is reserved for the Chatbot React frontend)
   - Pre-bootstrapped Admin Account:
     - **Email:** `admin@example.com`
     - **Password:** `admin123456`
   - Pre-bootstrapped API Keys:
     - **Public Key:** `pk-lf-local-chatbot-key`
     - **Secret Key:** `sk-lf-local-chatbot-key`
3. **Local Backend Configuration (`BE/.env`)**:
   When running the FastAPI backend locally outside Docker:
   ```bash
   LANGFUSE_ENABLED=true
   LANGFUSE_PUBLIC_KEY=pk-lf-local-chatbot-key
   LANGFUSE_SECRET_KEY=sk-lf-local-chatbot-key
   LANGFUSE_HOST=http://localhost:3001
   LANGFUSE_RELEASE=0.1.0
   LANGFUSE_ENVIRONMENT=development
   ```
   Inside Docker Compose, the backend automatically uses `http://langfuse:3000`.

---

## 3. Observing Traces in Langfuse Dashboard

### 1. Root Trace (Main Agent Run)
Each user question creates a trace named `MainAgent` (or direct stream):
- **Input**: User prompt / conversation history.
- **Latency**: Total execution time from query start to streaming completion.
- **Metadata**: Model name, provider, chunk limits, session ID.

### 2. Tool Spans
- `search_documents`: Captures query arguments (`query`, `filename_filter`, `top_k`), retrieval duration, and returned XML passages.
- `list_indexed_documents`: Captures available documents and counts.

### 3. Subagent Spans (`task`)
When the coordinator delegates work to a subagent:
- A child span named `Subagent:<name>` (e.g. `Subagent:document_analyst`) appears.
- It displays the delegated instruction, the subagent's internal ReAct reasoning steps, tool calls made within the subagent, and the final synthesis returned to the coordinator.
- Use the dashboard filter `tags = subagent:document_analyst` to audit all subagent executions independently.

---

## 4. Verification & Testing

Run the test suite to verify that Langfuse callback propagation works without external dependencies:

```bash
# Test Langfuse service factory & graceful degradation
uv run pytest BE/tests/test_langfuse_service.py -v

# Test chat router callback injection
uv run pytest BE/tests/test_chat_router_langfuse.py -v

# Test DeepAgent subagent delegation callback propagation
uv run pytest BE/tests/test_subagent_deepagent_tracing.py -v

# Test llm-utils-subagent SubagentTool callback propagation
uv run pytest RAG_package/packages/llm-utils-subagent/tests/test_subagent_callbacks.py -v

# Test End-to-End trace hierarchy
uv run pytest BE/tests/test_e2e_agent_subagent_tracing.py -v
```
