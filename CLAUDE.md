# CLAUDE.md

## Agent Rules & Workflow
- **Before Starting Any Task**: The agent MUST read `CLAUDE.md` first to gain a complete understanding of the project overview, architecture, directory structure, technology stack, and existing conventions before taking action.
- **After Completing Any Task**: The agent MUST update `CLAUDE.md` if the task introduced changes to architecture, packages/dependencies, configuration, setup/run commands, directory structure, or project conventions, ensuring future sessions remain accurate and up to date.

---

## Project Overview
**LLM Utils** is a modular, high-performance Vector/Hybrid RAG and multi-agent AI application framework. It is structured as a Python monorepo managed via **uv workspaces**, comprising **10 packages** (9 workspace member packages and 1 standalone agent tool library), alongside a FastAPI backend application and a React 19 / Vite 6 frontend interface.

---

## Architecture Summary

### Monorepo Packages Overview
```
                         ┌──────────────────┐
                         │  llm-utils-core  │
                         └────────┬─────────┘
                                  │ (Plugin Base & Loader)
                                  ▼
 ┌────────────────┬───────────────┬────────────────┬─────────────────┐
 │ llm-utils-llm  │ llm-utils-vec │ llm-utils-parse│llm-utils-rerank │
 └────────────────┼───────────────┼────────────────┴─────────────────┘
                  │               │
                  ▼               ▼
        ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
        │  llm-utils-rag   │  │  llm-utils-sub   │  │  llm-utils-mcp   │
        └────────┬─────────┘  └──────────────────┘  └──────────────────┘
                 │
                 ▼
        ┌──────────────────┐  ┌───────────────────────┐
        │llm-utils-graph-rag│  │ agent_tool_packages   │
        └──────────────────┘  └───────────────────────┘
```

1. **`llm-utils-core`**: Defines plugin base interfaces (`TaskPlugin`) and dynamic loader logic via Python entry points.
2. **`llm-utils-llm`**: Model provider factory (`LLMFactory`, `EmbeddingsFactory`) for OpenAI and Anthropic models.
3. **`llm-utils-vector`**: Provider implementations for vector stores, including Qdrant and PostgreSQL (`pgvector`).
4. **`llm-utils-parser`**: Multi-format document parser supporting PDF (PyMuPDF), Office documents, code files, and OCR engine integrations (Tesseract, PaddleOCR, DeepSeek, Docling).
5. **`llm-utils-reranker`**: Second-stage reranking capabilities including FlashRank, CrossEncoder, LLM-based rerankers, and Maximal Marginal Relevance (MMR) post-reranking diversity selection (`apply_mmr_to_documents`, `compute_mmr`).
6. **`llm-utils-rag`**: Core RAG package providing `IndexingService`, `QueryService`, `DeletionService`, `ParentChildChunker` (Small-to-Big), `ContextualChunkerWrapper` (Anthropic-style localized chunk contextualization with concurrent async batching), `LateChunkerWrapper` (boundary context framing & character/token span tracking), `QueryTransformPipeline` (Step-Back, Decomposition, Expansion, Contextual), `HybridRetriever` (Dense PGVector + Sparse BM25 via Weighted RRF), Cross-Encoder/FlashRank/LLM Reranking with MMR Diversity Selection, and `AdaptiveRAGPipeline` (parallel `DocumentGrader` + `QueryRewriter`).
7. **`llm-utils-graph-rag`**: Standalone Graph RAG library package in the monorepo (not used by the active `BE/` & `FE/` application).
8. **`llm-utils-subagent`**: Wrapper framework for building stateless subagents (Simple, ReAct, and Graph subagents).
9. **`llm-utils-mcp`**: Model Context Protocol (MCP) server, FastMCP integrations, and OpenAPI transformation utilities.
10. **`agent_tool_packages`**: Standalone tool library (`agent-tool-library`) implementing utility tools compatible with LangChain.

### Backend Architecture (`BE/`)
- **Agent Subsystem (`BE/app/agent/`)**:
  - `graph.py`: Main LangGraph agent state machine executing multi-turn workflows (`check_prompt_injection` -> `execute_agent` / `respond_unsafe`) with an iterative 4-step Agentic Retrieval Loop (Plan -> Multi-Path Search -> Critique/Reformulate -> Cited Synthesis with numbered `[1]`, `[2]` bracket citations). Invocations in `chat_router.py` pass a configurable `recursion_limit` (default: 100, configurable via `AGENT_RECURSION_LIMIT` / `RECURSION_LIMIT` env or `agent.recursion_limit` in YAML) to support long multi-turn tool loops without hitting LangGraph's default 25-step cap. Features `create_traced_task_tool` patching DeepAgents to inject `RunnableConfig` into subagent delegations, ensuring full hierarchical Langfuse tracing with `subagent:<name>` tags.
  - `context_optimizer.py`: High-efficiency, zero-LLM context optimization engine providing:
    - **Tool Message Pruning**: Folds prior large tool output payloads in multi-step agent reasoning into compact metadata, preserving recent evidence and slashing context window bloat by 60-80%.
    - **Deterministic History Trimming**: Sliding window ensuring strict Human/AI turn validation without extra LLM summarizer calls.
    - **XML Passage Layout & Lost-in-the-Middle Mitigation**: Formats retrieved passages using concise XML tags (`<passage ...>`) and alternates high-confidence passages at context boundaries for maximum LLM attention.
  - `llm.py`: Unified LLM factory supporting Anthropic and OpenAI backends.
  - `security.py`: Guardrail engine checking for prompt injection, jailbreak attempts, and malicious input.
  - `tools.py`: LangChain structured tool declarations exposing 3 SOTA retrieval tools over PostgreSQL `pgvector`:
    - `list_indexed_documents`: Lists all uploaded documents, their status, and chunk counts.
    - `search_documents`: Runs the 5-stage SOTA retrieval pipeline (Query Transform -> Hybrid Dense+BM25 RRF with expanded candidate pool k=35 -> Cross-Encoder Rerank with MMR Diversity -> Adaptive CRAG -> Parent-Child Expansion) with optional `filename_filter` and `top_k`.
    - `get_document_chunks`: Reads sequential passages of a specific document by `filename` with pagination (`limit`, `offset`).
- **Services Layer (`BE/app/services/`)**:
  - `registry.py`: Thread-safe, lazy-initialized singleton manager (`get_services()`) managing shared RAG services (`RAGPlugin`, `IndexingService`, `QueryService`, `DeletionService`, `Reranker`).
  - `cache_service.py`: High-speed `SemanticCacheService` backed by PostgreSQL (`semantic_query_cache`) with cosine similarity matching ($\ge 0.95$) and automatic invalidation on document indexing/deletion.
  - `router_service.py`: `QueryRouterService` for fast intent classification, routing conversational greetings and non-factual chat directly to the LLM while dispatching informational questions to full Agentic RAG.
  - `document_service.py`: Manages PostgreSQL document metadata and async background vector indexing/deletion pipelines.
  - `file_storage.py`: Handles raw file upload storage and retrieval using MinIO S3 object storage.
  - `langfuse_service.py`: Centralized Langfuse observability and distributed tracing service providing request-scoped `CallbackHandler` instances, session tracking, subagent tagging, and safe event flushing.

### Frontend Architecture (`FE/`)
- **Stack**: React 19, TypeScript 5.8, Vite 6, Tailwind CSS v4, Express 4 server (`server.ts` proxying API and WebSocket traffic to FastAPI).
- **Core Components**:
  - `ThinkingPanel.tsx`: Displays model reasoning and step-by-step thinking output.
  - `ToolCallBadge.tsx` & `ToolCallGroup.tsx`: Renders tool execution progress (`search_documents`) and call arguments.
  - `MarkdownRenderer.tsx`: Renders Markdown with KaTeX math notation and interactive inline citation badges (`[1]`, `[2]`).
  - `CitationInspectorModal.tsx`: Flyout modal displaying cited document filename, chunk offset, relevance score, and the original excerpt text.
  - `Sidebar.tsx` & `ChatArea.tsx`: Chat history management, document upload/delete panel, grounded sources list, and streaming chat interface.
- **Verification**: Node Playwright scripts (`verify_chat.cjs`, `verify_custom_modals.cjs`) for E2E validation.

---

## Directory Structure
```
graph_rag/
├── BE/                            # Backend FastAPI Application
│   ├── app/                       # Application source package
│   │   ├── agent/                 # LangGraph Agent & Guardrails Engine
│   │   │   ├── graph.py           # LangGraph workflow definition & state graph
│   │   │   ├── context_optimizer.py # Zero-LLM context optimizations (tool pruning, history trimming, XML layout)
│   │   │   ├── llm.py             # LLM provider factory (Anthropic / OpenAI)
│   │   │   ├── security.py        # Security & prompt injection guardrails
│   │   │   └── tools.py           # Vector RAG structured tool (search_documents)
│   │   ├── services/              # Application logic & service registry
│   │   │   ├── registry.py        # Thread-safe lazy RAG service registry
│   │   │   ├── document_service.py# Document metadata & background vector indexing
│   │   │   └── file_storage.py    # MinIO S3 object storage service
│   │   ├── routers/               # FastAPI route definitions (chat, config, docs)
│   │   ├── schemas/               # Pydantic request/response models
│   │   ├── config.py              # Configuration manager & YAML parser
│   │   ├── database.py            # SQLAlchemy database sessions
│   │   └── models.py              # ORM models (Document)
│   ├── alembic/                   # PostgreSQL schema migration scripts
│   ├── graph_rag_config.yaml      # Unified system configuration file
│   ├── main.py                    # FastAPI server entry point
│   └── requirements.txt           # Python dependencies for BE
├── FE/                            # Frontend Web Application
│   ├── src/                       # React 19 source code
│   │   ├── components/            # UI components (ThinkingPanel, Sidebar, ChatArea, etc.)
│   │   └── App.tsx                # Main frontend application component
│   ├── server.ts                  # Express 4 API & WebSocket proxy server
│   ├── verify_chat.cjs            # Chat E2E test script
│   ├── verify_custom_modals.cjs   # Deletion modal verification script
│   ├── package.json               # Node.js dependencies & scripts
│   └── vite.config.ts             # Vite build configuration
├── RAG_package/                   # Monorepo Workspace Container
│   ├── Makefile                   # Makefile shortcuts for demos and environment setup
│   ├── pyproject.toml             # UV workspace configuration
│   ├── packages/                  # Workspace Member Packages
│   │   ├── llm-utils-core/        # Plugin base & loader
│   │   ├── llm-utils-llm/         # LLM & Embeddings factory
│   │   ├── llm-utils-vector/      # Qdrant & PGVector providers
│   │   ├── llm-utils-parser/      # Multi-format parser & OCR package
│   │   ├── llm-utils-reranker/    # Reranking engines (FlashRank, CrossEncoder, LLM)
│   │   ├── llm-utils-rag/         # Core Vector/Hybrid RAG & services
│   │   ├── llm-utils-graph-rag/   # Standalone Graph RAG library package
│   │   ├── llm-utils-subagent/    # Simple, ReAct, and Graph subagents
│   │   ├── llm-utils-mcp/         # MCP server, adapters & OpenAPI generator
│   │   └── agent_tool_packages/   # Standalone general agent tools library
│   └── uv.lock                    # Monorepo lockfile
├── .agents/                       # Agent rule sets & customizations
└── README.md                      # General repository documentation
```

---

## Setup & Running Demos

### 1. Full Stack Deployment (Docker Compose - Recommended)

#### Linux with NVIDIA GPU:
```bash
cp .env.docker.example .env
# Edit .env to set your OPENAI_API_KEY or ANTHROPIC_API_KEY
docker compose up --build -d
```

#### macOS (Apple Silicon / Intel Mac without NVIDIA GPU):
```bash
# macOS cannot run NVIDIA GPU runtime; use docker-compose.mac.yml
docker compose -f docker-compose.mac.yml up --build -d
```
> **Note on Docker builds:** `.dockerignore` files are maintained in both the root directory and `FE/` to ensure host-specific directories (especially `FE/node_modules` containing macOS native binaries like `esbuild`) are not copied into Linux Docker images during `COPY . .`.


### 2. Local Development Setup

#### Infrastructure Setup (Docker Databases & Observability)
```bash
docker compose up postgres minio langfuse -d
```

- **Langfuse Observability Dashboard (Self-hosted on Port 3001)**:
  - URL: `http://localhost:3001`
  - Admin login: `admin@example.com` / `admin123456`
  - Pre-bootstrapped Keys: `pk-lf-local-chatbot-key` / `sk-lf-local-chatbot-key`
  - Inspect full trace tree, subagent spans (`subagent:document_analyst`), tool arguments, latency, and token consumption.

#### Workspace Installation
```bash
cd RAG_package
make setup-all
```

#### Application Launch Commands

- **Backend Server (FastAPI on Port 8000)**:
  ```bash
  cd BE
  uv run alembic upgrade head
  uv run python main.py
  ```

- **Frontend Application (Express / Vite on Port 3000)**:
  ```bash
  cd FE
  cp .env.example .env
  npm run dev
  ```
