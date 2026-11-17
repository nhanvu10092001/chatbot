# CLAUDE.md

## Agent Rules & Workflow
- **Before Starting Any Task**: The agent MUST read `CLAUDE.md` first to gain a complete understanding of the project overview, architecture, directory structure, technology stack, and existing conventions before taking action.
- **After Completing Any Task**: The agent MUST update `CLAUDE.md` if the task introduced changes to architecture, packages/dependencies, configuration, setup/run commands, directory structure, or project conventions, ensuring future sessions remain accurate and up to date.

---

## Project Overview
**LLM Utils** is a modular, high-performance **Unified File Storage, Multimodal Image Service & Vector/Hybrid RAG** multi-agent AI application framework. It is structured as a Python monorepo managed via **uv workspaces**, comprising **10 packages** (9 workspace member packages and 1 standalone agent tool library), alongside a FastAPI backend application (`BE/`), an OpenCLIP `ViT-L-14` multimodal embedding microservice (`clip-service/`), Kafka background workers (`workers/`), and a React 19 / Vite 6 frontend interface (`FE/`).

All uploaded files (documents, images, code, spreadsheets, presentations up to 50MB) are assigned **UUIDv7 (`file_id`)** primary keys (`files` table) and interacted with by UUIDv7 across all APIs, Kafka workers, PGVector chunks, and LangGraph agent tools.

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
2. **`llm-utils-llm`**: Model provider factory (`LLMFactory`, `EmbeddingsFactory`) for OpenAI, Anthropic, Custom OpenAI-compatible endpoints (defaults `max_tokens=1_000_000` to prevent output cutoff on long chain-of-thought/reasoning models), local models, and `LLMListwiseRerankCompressor` with strict Structured Output schema (`LLMListwiseRerankResult`). All LLM structured outputs across all packages strictly require Pydantic structured schemas via `.with_structured_output` (zero raw JSON prompt instructions or `json.loads` parsing).
3. **`llm-utils-vector`**: Provider implementations for vector stores, including Qdrant and PostgreSQL (`pgvector`).
4. **`llm-utils-parser`**: Multi-format file parser supporting PDF (PyMuPDF selective page-by-page hybrid extraction: native digital text by default, single-page OCR rasterization strictly only for sparse pages with <100 characters, embedded image OCR for figures/diagrams on digital pages, and `VLMPDFExtractor` for Vision-Language Model parsing preserving LaTeX math formulas, matrices, tables, and Vietnamese kerning using parallel `asyncio` coroutines with default concurrency of 6, per-page request timeouts (90s configurable via `VLM_PAGE_TIMEOUT`), and instant connection-failure circuit breaking to prevent head-of-line blocking on offline hosts), Office documents (`.docx`, `.pptx`, `.xlsx`, `.xls`, `.xlsm` with native `python-docx`, `python-pptx`, `openpyxl`, `pandas`, `xlrd`, merged cells forward-fill, and structured Markdown table serialization with header preservation), 20+ code file formats (extracted verbatim by default so chunk line numbers match the source; set `code.use_language_parser: true` to re-enable LangChain `LanguageParser`), `TextCleaner` (preserves code indentation for `file_type="code"`; `preserve_segment_markers=True` keeps `--- Page N ---` markers for chunk locators), and OCR engine integrations (Tesseract, PaddleOCR, DeepSeek, Docling).
5. **`llm-utils-reranker`**: Second-stage reranking capabilities including FlashRank, CrossEncoder, LLM-based rerankers (with non-blocking `asyncio.to_thread` scoring in `rerank`), and Maximal Marginal Relevance (MMR) post-reranking diversity selection (`apply_mmr_to_documents`, `aapply_mmr_to_documents`, `compute_mmr` with candidate pool capping `max(top_k * 3, 15)` to eliminate embedding generation bottlenecks).
6. **`llm-utils-rag`**: Core RAG package providing `IndexingService` (stamps `file_id` UUIDv7 and `content_preview` on chunks, supports direct `text_content` indexing), `QueryService` (strictly separated sync/async query paths via `RetrieverFactory.create_retriever` / `acreate_retriever`, supporting single `file_id` and multi-file `file_ids` `$in` filtering), `DeletionService` (deletes vectors by `file_id`), `ParentChildChunker` (structure-aware hierarchical chunking with `content_kind` profiles `text` | `code` | `spreadsheet` | `presentation`, char- or token-based sizing via the embedding model tokenizer, heading/symbol/slide breadcrumb injection, Markdown/CSV table header continuity across parent boundaries, and structural locators `page_start`/`page_end`, `slide_start`/`slide_end`, `sheet_name`, `line_start`/`line_end` on every chunk), per-data-type chunking profiles (`factories/chunking_profiles.py`: `resolve_chunking_profile`, `detect_content_kind`; activated with `chunking_config={"provider": "profile"}`), structure helpers (`utils/chunking/structure.py`: segment marker detection, `CodeSymbolIndex`, `format_locator`, `get_length_function`), `ContextualChunkerWrapper`, `LateChunkerWrapper`, `QueryTransformPipeline`, `HybridRetriever` (Dense PGVector + Sparse `BM25Retriever.from_vectorstore` / `afrom_vectorstore` via Weighted RRF), Cross-Encoder/FlashRank/LLM Reranking with MMR Diversity Selection, and `AdaptiveRAGPipeline`.
7. **`llm-utils-graph-rag`**: Standalone Graph RAG library package in the monorepo (not used by the active `BE/` & `FE/` application).
8. **`llm-utils-subagent`**: Wrapper framework for building stateless subagents (Simple, ReAct, and Graph subagents).
9. **`llm-utils-mcp`**: Model Context Protocol (MCP) server, FastMCP integrations, and OpenAPI transformation utilities.
10. **`agent_tool_packages`**: Standalone tool library (`agent-tool-library`) implementing utility tools compatible with LangChain.

### Microservice Architecture (MCP Tool Servers + Workers + CLIP Service + Nango OAuth)

The system uses an **event-driven and out-of-process microservice architecture** so heavy workloads never block the main FastAPI `backend` API server or WebSocket chat stream:
1. **Dedicated MCP Tool Server (`mcp-server/`, `graph_rag_mcp_server`, port `8003`)**:
   - Standalone microservice container built from `mcp-server/Dockerfile` (`mcp-server/main.py` & `mcp-server/tools/`), executing all **17 Agent Tools** out-of-process via the **Model Context Protocol (MCP / JSON-RPC 2.0)** (`GET /health`, `GET|POST /mcp/tools/list`, `POST /mcp/tools/call`, and SSE `/sse-mcp`).
   - Offloads CPU/GIL-heavy and I/O-heavy operations — including 5-stage Hybrid RAG (`QueryService` + PGVector + BM25 + Cross-Encoder Reranking `BAAI/bge-reranker-large`), OpenCLIP `ViT-L-14` image searches, Vision LLM inspection, live web search/scraping, sandboxed Python calculator, and persistent user memory / daily tasks — out of `graph_rag_backend`.
   - `BE/app/agent/tools/mcp_client.py` (`wrap_tool_as_mcp_proxy`) forwards per-turn Zero-Trust `RunnableConfig["configurable"]` (`user_id`, `selected_file_ids`, `strict_empty_file_scope`) in `_meta.configurable` over non-blocking `httpx.AsyncClient` connection pools with default 300s timeout (`MCP_TIMEOUT=300`), with automatic local fallback (`MCP_FALLBACK_LOCAL=true`) when running standalone tests.
   - **Out-of-Prompt RAG Citations & Scores**: MCP tools (`search_documents`) omit raw numeric scores (`rerank_score`, `hybrid_rrf_score`, `mmr_rank`, `sim`) from the prompt text (`content[0].text`) to avoid token bloat and LLM reasoning bias, while returning full structured scores in MCP response `_meta.citations`. `BE/app/services/citation_context.py` captures these citations per turn and streams them directly to the Frontend WebSocket (`{"type": "citations"}`), allowing `CitationInspectorModal` to render match percentages and metrics seamlessly.
2. **Dedicated Nango Personal Tools MCP Server (`nango-mcp/`, `graph_rag_nango_mcp`, port `8005`)**:
   - Standalone microservice container built from `nango-mcp/Dockerfile` (`nango-mcp/main.py`), exposing personal services tools (`gmail_search_emails`, `gmail_send_email`, `google_calendar_list_events`, `google_calendar_create_event`, `outlook_search_emails`) via **MCP JSON-RPC 2.0** (`GET /health`, `GET|POST /mcp/tools/list`, `POST /mcp/tools/call`, and SSE `/sse-mcp`).
   - Strictly enforces per-turn Zero-Leakage: requires `user_id` in `_meta.configurable` and forwards requests to the self-hosted Nango Server proxy with header `Connection-Id: {user_id}`. Rejects unauthenticated calls with JSON-RPC error code `-32001`.
3. **Self-Hosted Nango OAuth Server (`nango-server`, `nangohq/nango-server:hosted`, ports `3003:3003`, `3009:3009`)**:
   - 100% open-source OAuth platform running directly on PostgreSQL (initialized via `scripts/init-nango-db.sh`), providing secure token management, automatic token refresh, and a Unified Proxy for Gmail, Google Calendar, and Microsoft Outlook.
4. **Kafka Background Workers (`workers/`)**:
   - The FastAPI API server publishes task messages keyed by `file_id` (UUIDv7) to **Kafka** (KRaft mode, no ZooKeeper) via `mq_packages`. Independent consumer workers process file parsing, OCR (Tesseract `vie+eng` + PaddleOCR circuit-breaker fallback), Vision auto-captioning, CLIP embedding, text indexing, and deletion asynchronously and fire **HMAC-SHA256 signed webhooks** back to the API to update file status and extracted metadata in PostgreSQL (`files` table).

```
  ┌────────────┐  MCP JSON-RPC (port 8003)  ┌──────────────────────┐
  │            │ ─────────────────────────► │  MCP Tool Server     │ ──► Hybrid RAG + Cross-Encoder Reranker
  │            │                            │  (17 Agent Tools)    │ ──► CLIP Service + Vision LLM + Web
  │            │  MCP JSON-RPC (port 8005)  └──────────────────────┘
  │            │ ─────────────────────────► ┌──────────────────────┐
  │  FastAPI   │   (Connection-Id: user_id) │  Nango MCP Server    │ ──► Nango Proxy (port 3003)
  │  Backend   │                            │  (Personal Tools)    │     └──► Google / Microsoft APIs
  │ (Non-Block)│                            └──────────────────────┘
  │            │        produce             ┌───────────────┐   consume    ┌──────────────────┐
  │            │ ─────────────────────────► │  Kafka (KRaft) │ ──────────► │  Index Worker    │ ──► CLIP Service (ViT-L-14)
  │            │                            │                │             │  Delete Worker   │ ──► Vision LLM + OCR
  │            │ ◄───────────────────────── │  DLQ Topics    │ ◄────────── │  DLQ Scheduler   │
  └────────────┘        webhook             └───────────────┘   retry      └──────────────────┘
```

- **CLIP Service (`clip-service/`)**: Dedicated FastAPI microservice serving OpenCLIP `ViT-L-14` (`laion2b_s32b_b82k`, 768-dim L2-normalized vectors) on port `8084`:
  - `POST /v1/embeddings/image` & `POST /v1/embeddings/image/bytes` — 768-dim visual embedding from image file or raw bytes.
  - `POST /v1/embeddings/text` & `POST /v1/embeddings/text/batch` — 768-dim cross-modal text embedding in the same vector space.
  - `GET /health` — Readiness and device check.
- **Voice Service (`voice-service/`)**: Dedicated FastAPI microservice running on port `8086` combining Speech-to-Text (**`faster-whisper-medium`**) and Text-to-Speech (**`k2-fsa/OmniVoice`** 0.6B Multilingual Zero-Shot TTS):
  - `GET /health` — Readiness and device check for both Whisper and OmniVoice models.
  - `POST /v1/audio/transcriptions` — OpenAI-compatible STT endpoint (faster-whisper).
  - `POST /v1/audio/speech` — OpenAI-compatible TTS endpoint (k2-fsa/OmniVoice synthesis).
  - `POST /v1/audio/speech/clone` — Zero-shot voice cloning with reference audio input.
  - Interfaced via `BE/app/services/voice_service_client.py` and exposed to users via `BE/app/routers/voice_router.py` (`/api/voice/transcribe`, `/api/voice/synthesize`, `/api/voice/health`).
- **Producer**: `BE/app/services/mq_producer_service.py` — Singleton service injected via FastAPI dependency. Serializes `IndexDocumentTaskMessage` / `DeleteDocumentTaskMessage` (with UUIDv7 `file_id`, `minio_key`, `file_type`, `mime_type`, `file_size`) and publishes to `document.index` / `document.delete` topics.
- **Workers** (`workers/`):
  - `base_worker.py` — `BaseWorker(AbstractConsumer)` with exponential backoff retries, DLQ routing after max retries, non-retryable missing object handling (`NoSuchKey` / deleted storage keys cleanly abort without retry/DLQ loops), pre-execution cancellation checks (`should_skip`), mid-execution cooperative cancellation via `TaskCancelledException` (aborts in-flight tasks cleanly without retry loops, DLQ routing, or completion webhooks, safely committing the MQ offset), and HMAC-SHA256 signed webhook callbacks supporting `file_id` (UUIDv7), `width`, `height`, `caption`, `ocr_text`, `thumbnail_key`, and `extracted_metadata`.
  - `index_worker.py` — Unified multi-type indexing pipeline:
    - Pre-execution and in-flight cooperative cancellation checks verify whether the file was cancelled/deleted (`deleting` or `deleted` status in DB, or record missing from DB/MinIO) or already indexed (`status=indexed` in DB). Mid-execution checkpoints (`check_cancellation`) are checked before/after MinIO download, across all image extraction stages (EXIF, CLIP, Vision LLM captioning, OCR, text dual-indexing), across page-by-page VLM PDF coroutines (`VLMPDFExtractor` immediately cancels all remaining page tasks when cancellation is detected), and across RAG chunking and vectorstore insertion (`IndexingService.index_sync` / `index_async`). If cancelled, indexing gracefully aborts via `TaskCancelledException` and commits the Kafka offset without retries, DLQ spam, or redundant re-processing.
    - Kafka consumer uses `max_poll_records=1` and `max_poll_interval_ms=1800000` (30 minutes configurable via `KAFKA_MAX_POLL_INTERVAL_MS`), with `CommitFailedError` handling in `AbstractConsumer` so long-running multi-page VLM/OCR extractions do not trigger rebalance crashes.
    - **For Images**: Synchronously generates CLIP `ViT-L-14` vector into PGVector `images` collection at upload time (`store_clip_vector_sync`), followed asynchronously by 300x300 thumbnail (`thumbnails/{file_id}_thumb.jpg`), OCR text extraction, Vision LLM auto-captioning + tags, and dual-indexing combined caption + OCR text into PGVector `documents` collection with `file_id`.
    - **For Documents / Code / Spreadsheets / Presentations**: For PDFs with user-configured LLM (worker resolves live user settings directly from PostgreSQL via file owner `user_id`; Kafka index task messages do not carry serialized `llm_config`), routes through `VLMPDFExtractor` with parallel `asyncio` page-by-page Vision OCR (default 6 coroutines bounded by `asyncio.Semaphore`, per-page 90s timeout configurable via `VLM_PAGE_TIMEOUT`, instant circuit breaker on connection failure, and strict zero-fallback: no fallback to digital text and no fallback to standard parser; on failure, immediately returns `status: "failed"` and delivers the explicit error message via webhook callback) + Markdown/LaTeX conversion; indexes via `ParentChildChunker` with page locators parsed from `<!-- Page N -->` markers; all other formats (Office, Code, Spreadsheets, Presentations, Text) pass `chunking_config={"provider": "profile", "file_type": file_type}` so `IndexingService.resolve_chunking_config` picks a per-data-type profile by extension (code → language separators + `file > Class > method` breadcrumbs + line ranges; spreadsheet/CSV → sheet-bounded parents, row-boundary children, repeated headers; presentation → slide-bounded parents + `Slide N: title` breadcrumbs; text/PDF → heading-aware + `page_start/page_end`), sized in embedding-model tokens (defaults parent 1500 / child 320 tokens, code child 400; tune via `chunking.profile` in `graph_rag_config.yaml`). The resolved profile is reported in `extracted_metadata.chunking`. Files indexed before this change keep their old chunks until re-uploaded. Chunks carry enriched metadata (`language`, `line_count`, `sheet_names`, `slide_count`, `header_path`, `content_preview`), embedding and storing vectors in PGVector `documents` collection with `file_id`.
  - `delete_worker.py` — Deletes text vectors from PGVector `documents`, CLIP vectors from PGVector `images`, and original + thumbnail objects from MinIO (`minio_key`, `thumbnail_key`) → webhook `status=deleted`.
  - `dlq_scheduler.py` — Every 5 minutes, drains `*.dlq` topics and re-enqueues failed messages (up to `DLQ_MAX_RETRIES=5` times).
- **Webhook**: `BE/app/routers/webhook_router.py` — `POST /api/internal/webhooks/task-complete` verifies HMAC-SHA256 signature with 5-minute replay protection, updates the `StorageFile` record in PostgreSQL (`files` table), invalidates semantic cache, and broadcasts a live SSE event to all connected browser clients via `file_event_bus`. Files are initially marked `queued` upon upload to MinIO and Kafka task dispatch; workers fire a `status=processing` webhook on first pickup (attempt 1) so the frontend transitions from `queued` → `processing` immediately, followed by `status=indexed` (or `status=failed`) upon completion.
- **File Event Bus**: `BE/app/services/file_event_bus.py` — In-process SSE pub/sub bus (`subscribe`, `unsubscribe`, `broadcast_file_event`). One `asyncio.Queue` per connected SSE client, stored in a `WeakSet` for automatic GC on disconnect.
- **SSE Stream**: `GET /api/internal/events/files` (auth-gated) — Browser-consumed Server-Sent Events stream delivering real-time file status events (`processing`, `indexed`, `failed`, `deleted`) without polling. Proxied through Express `server.ts` using a streaming-aware `createProxyMiddleware` route.

### Backend Architecture (`BE/`)
- **Zero-Trust Authentication & Multi-Tenant Isolation (`BE/app/auth/`)**:
  - **Mandatory Authentication**: Every user must authenticate via Email/Username + Password (`POST /api/auth/login` or `POST /api/auth/register`). Client/Enterprise API keys (`X-API-Key`) and anonymous fallback have been completely removed. Web authentication strictly uses pure Zero-Trust Dual-Token (JWT Access Token in memory + rotating HttpOnly refresh cookie).
  - **Dual-Token Cryptographic Engine (`BE/app/auth/security.py`, `BE/app/auth/dependencies.py`)**:
    - **Password Hashing**: `Argon2id` (`argon2-cffi` with RFC-compliant fallback) + password policy enforcement.
    - **Short-Lived JWT Access Token (`HS256`, 15m TTL)**: Held strictly in frontend memory (`FE/src/authClient.ts`) to prevent XSS token theft; includes `sub` (`user_id`), `role`, `sid`, and `jti`.
    - **Rotating `HttpOnly` Refresh Token Cookie (`claude_refresh_token`, 14d TTL)**: 384-bit CSPRNG token stored as a `SHA-256` digest in `auth_sessions` (`AuthSessionRecord`) with `token_family_id` tracking. If a rotated refresh token is replayed, the entire token family is immediately revoked (**Token Family Reuse Detection**).
    - **Brute-Force Protection**: Locks account for 15 minutes (`HTTP 423 Locked`) after 5 consecutive failed password attempts; Admins can unlock accounts via `PATCH /api/admin/users/{user_id}`.
  - **Per-User LangChain LLM Provider Architecture (Strict No-Fallback)**:
    - **No Global System LLM**: All system default LLM configurations have been completely eliminated from `.env`, `graph_rag_config.yaml`, and `BE/app/config.py`. The application operates on a strict per-user basis.
    - **Self-Configuration for Every User**: Every user (including Admin) configures their own LLM Provider, Host/Base URL, API Key, and Model via Settings (`SettingsModal` -> tab "Nhà cung cấp AI").
    - **Full LangChain Ecosystem (10 Providers Supported)**:
      1. `openai` (`langchain-openai`)
      2. `anthropic` (`langchain-anthropic`)
      3. `google_genai` (`langchain-google-genai`)
      4. `groq` (`langchain-groq`)
      5. `mistral` (`langchain-mistralai`)
      6. `ollama` (`langchain-ollama`)
      7. `deepseek` (`langchain-openai` via DeepSeek API base)
      8. `openrouter` (`langchain-openai` via OpenRouter API base)
      9. `together` (`langchain-openai` via Together API base)
      10. `custom_openai` (any custom OpenAI-compatible server like vLLM, LM Studio, Ollama OpenAI proxy)
    - **Strict Dynamic Model Guardrail & Zero-Fallback Policy**:
      - Users cannot manually enter arbitrary model names. Models are dynamically fetched live from the provider API + host via `POST /api/user/llm-settings/models` (or read from cached models).
      - **Strict No-Fallback**: The system contains NO fake, mock, or alias models. Presets such as `gemini-4-argon-*`, `Fable 5 argon`, `Opus 5 - 3.8 flash`, `claude-opus-4-7/4-8`, and `claude-haiku-*` are completely removed.
      - **UI Guardrail & Error Isolation**: If no models are authorized or available, the UI displays an empty indicator with no fallback mock selection. Crucially, validation errors from third-party LLM providers (e.g. invalid Anthropic or OpenAI API keys) return `HTTP 400 Bad Request` instead of `HTTP 401 Unauthorized` so that the frontend's Zero-Trust Fetch Interceptor does not mistake third-party API key failures for chatbot session expiration (`forceExpireToLogin`).
      - **Resilient LLM Lifecycle & Context Sanitization**:
        - `BE/app/agent/llm.py` performs deep health checks (`_is_closed_client`) on cached LangChain Chat Model instances across async execution turns. If the underlying HTTP/async client is closed (e.g., from task cancellation or timeout), it automatically evicts the dead instance and clears `langchain_openai`'s internal `lru_cache` (`cu._cached_async_httpx_client.cache_clear()`), re-instantiating a fresh connection.
        - `BE/app/agent/context_optimizer.py` and `BE/app/services/chat_stream_service.py` sanitize and filter out transient execution error messages (`Connection error.`, `Quá trình phản hồi đã bị dừng`, `Security System Warning`, or messages with `errorMessage`/`error=True`) from conversational memory before sending to LangChain.
        - `BE/app/agent/security.py` isolates infrastructure/network connection errors from adversarial prompt injection, surfacing clean `⚠️ Lỗi kết nối AI` messages instead of falsely flagging connection drops as security violations.
    - **Admin Monitoring & Self-Configuration**: Admins can inspect each user's configured provider, host, model, and masked API key in the Admin Console (`/api/admin/users`), reveal or copy the API key via `GET /api/admin/users/{user_id}/api-key`, and configure their own personal LLM settings through the standard Settings modal.
    - **Strict Gatekeeping**: If a user attempts to chat or send a message without configuring an LLM, the frontend displays a warning banner and prompts the user to configure their settings; the backend strictly rejects the execution with `RuntimeError` (`LLM_NOT_CONFIGURED`) without falling back to any default.
    - **Worker Multimodal Vision Integration**: Background index worker (`workers/index_worker.py`) queries the file owner's configured LLM from the `users` table to perform vision captioning and tagging, safely skipping captioning if the owner has not configured an LLM.
  - **Dynamic Tools & Skills RBAC Enforcement**:
    - System tools are cataloged and persisted in PostgreSQL `system_tools` table by `tool_id`.
    - Admins can assign specific `allowed_models`, `allowed_tools`, and `allowed_skills` per user via Admin Console (`/api/admin/users`).
    - Both Frontend and Backend enforce tool & skill hiding: `/api/capabilities` and `/api/skills` return only the tools/skills the user is authorized to see; at runtime `chat_stream_service.py` filters out any unauthorized `enabled_tools` or `skill_ids`.
  - **Per-User Multi-Tenant Isolation**: All user data tables (`files`, `user_memories`, `daily_tasks`, `projects`, `custom_skills`, `chat_threads`) and LangGraph Agent tools (`RunnableConfig["configurable"]["user_id"]`) are strictly isolated by `user_id`.
- **UUIDv7 & Domain Data Models (`BE/app/utils/uuid7.py`, `BE/app/models/`)**:
  - Domain-driven SQLAlchemy ORM package (`BE/app/models/`) replacing the legacy monolithic `models.py`:
    - `BE/app/models/auth.py`: `User` (`users`), `AuthSessionRecord` (`auth_sessions`).
    - `BE/app/models/storage.py`: `StorageFile` (`files`, with `scope_type` [`global` | `thread`] and `thread_id`), `Document` alias, `FileStatus`, `FileTypeCategory`.
    - `BE/app/models/thread_file.py`: `ThreadFile` (`thread_files` junction table with `thread_id`, `file_id`, `is_active`, `attached_at`).
    - `BE/app/models/workspace.py`: `CustomSkill` (`custom_skills`), `ProjectWorkspace` (`projects`), `ChatThread` (`chat_threads`).
    - `BE/app/models/memory.py`: `UserMemory` (`user_memories`), `DailyTask` (`daily_tasks`), `MemoryCategory`, `TaskStatus`, `TaskPriority`.
    - `BE/app/models/__init__.py`: Barrel export of all ORM models and enums.
  - RFC 9562 time-ordered `uuid7_str()` generator used as the primary key (`String(36)`) for `User` (`users`), `AuthSessionRecord` (`auth_sessions`), `ChatThread` (`chat_threads`), `StorageFile` (`files`), `UserMemory` (`user_memories`), and `DailyTask` (`daily_tasks`).
  - `User` (`__tablename__ = "users"`): Stores `id` (UUIDv7), `email`, `username`, `full_name`, `password_hash` (Argon2id), `role` (`admin` | `user`), `allowed_models`, `default_model`, `allowed_tools`, `allowed_skills` (JSONB), `is_active`, `failed_login_attempts`, `locked_until`, `last_login_at`, and per-user LLM provider configurations: `llm_provider` (e.g. `openai`, `anthropic`, `google_genai`, `groq`), `llm_host`, `llm_api_key`, `llm_model`, `llm_models_cache` (JSONB list of dynamically fetched models), and `llm_configs` (JSONB multi-provider settings map). Seeded via Alembic migrations (`b2c3d4e5f6a7`, `c3d4e5f6a7b8`) and centralized in `const.py` (`admin@claude.local`, `pro@claude.local`, `fast@claude.local`).
  - `LLMProviderConfig` (`__tablename__ = "llm_providers"`): Persists all supported LangChain LLM providers (`id`, `name`, `default_host`, `requires_api_key`, `key_prefix_hint`, `description`, `icon`, `is_enabled`, `sort_order`, `created_at`, `updated_at`) in PostgreSQL. Seeded via Alembic migration (`d4e5f6a7b8c9`). Allows backend and frontend to dynamically query and display providers without hardcoded UI lists.
  - `UserLLMProvider` (`__tablename__ = "user_llm_providers"`): Relational link between users and multiple configured LLM providers (`id` UUIDv7, `user_id`, `provider_id`, `api_key`, `host`, `selected_model`, `models_cache` JSONB, `is_active`, `created_at`, `updated_at`, unique on `(user_id, provider_id)`). Enables each user to configure multiple providers (e.g. OpenAI, Anthropic, Google Gemini, Ollama) and seamlessly switch or activate them. At chat runtime, the BE reads the user's active/selected provider + API key directly from this table. Created and migrated via Alembic (`e5f6a7b8c9d0`).
  - `UserMCPServer` (`__tablename__ = "user_mcp_servers"`): Stores user-managed Model Context Protocol (MCP) server configurations (`id` UUIDv7, `user_id`, `name`, `description`, `transport_type` [`sse` | `http` | `streamable_http` | `stdio`], `url`, `command`, `args` JSONB, `env` JSONB, `headers` JSONB, `is_active`, `status` [`connected` | `error` | `disconnected`], `last_error`, `tools_cache` JSONB). Created and migrated via Alembic (`f8a9b0c1d2e3`). Enables users to connect external MCP tool servers, toggle servers/individual tools, and dynamically inject them into the LangGraph coordinator agent.
  - `UserConnectedAccount` (`__tablename__ = "user_connected_accounts"`): Stores user-connected 3rd-party accounts and Composio OAuth integrations (`id` UUIDv7, `user_id`, `app_name` [e.g. `gmail`, `googlecalendar`, `outlook`, `github`, `slack`], `connection_id`, `account_identifier` [email/username], `status` [`ACTIVE` | `EXPIRED` | `REVOKED` | `PENDING`], `metadata_json` JSONB, `created_at`, `updated_at`). Enforces strict per-user multi-tenant Zero-Trust isolation so personal mail/calendar/drive tools never leak cross-user.
  - `SystemTool` (`__tablename__ = "system_tools"`): Persists all 18 agent tools (`id`, `name`, `category`, `category_label`, `description`, `is_enabled`, `created_at`, `updated_at`) in PostgreSQL so that Admins can toggle them globally or assign specific subsets to users.
  - `AuthSessionRecord` (`__tablename__ = "auth_sessions"`): Stores rotating refresh token sessions (`id` UUIDv7, `user_id`, `token_family_id`, `refresh_token_hash` SHA-256, `replaced_by_id`, `user_agent`, `ip_address`, `expires_at`, `revoked_at`).
  - `ChatThread` (`__tablename__ = "chat_threads"`): Stores server-persisted multi-tenant chat conversations (`id`, `user_id`, `title`, `starred`, `project_id`, `model_id`, `system_instruction`, `temperature`, `messages_json`).
  - `StorageFile` (`__tablename__ = "files"`): Stores `id` (UUIDv7), `user_id` (multi-tenant owner), `filename`, `file_type` (`document` | `image` | `code` | `spreadsheet` | `presentation`), `mime_type`, `extension`, `file_size`, `minio_key`, `thumbnail_key`, `status`, `chunk_count`, `width`, `height`, `caption`, `ocr_text`, `extracted_metadata` (JSONB), `scope_type` (`global` | `thread`), and `thread_id` (nullable UUIDv7 for thread-scoped files).
  - `ThreadFile` (`__tablename__ = "thread_files"`): Junction table (`id` UUIDv7, `thread_id`, `file_id`, `is_active`, `attached_at`, unique `(thread_id, file_id)`, migrated via Alembic `g1h2i3j4k5l6`) linking up to `MAX_FILES_PER_THREAD = 10` files per conversation thread with server-persisted active/inactive toggles.
  - `UserMemory` (`__tablename__ = "user_memories"`): Stores long-term persistent user facts (`id` UUIDv7, `user_id`, `category`, `content`, `importance` 1–5, `created_at`, `updated_at`).
  - `DailyTask` (`__tablename__ = "daily_tasks"`): Stores personal daily tasks (`id` UUIDv7, `user_id`, `title`, `description`, `status` [`todo` | `in_progress` | `done`], `priority` [`low` | `medium` | `high`], `due_date`, `created_at`, `updated_at`).
  - `CustomSkill` (`__tablename__ = "custom_skills"`): Stores user/admin-created custom Claude `SKILL.md` personas (`id` UUIDv7, `user_id`, `name`, `slug`, `description`, `icon`, `category`, `system_prompt`, `recommended_tools`).
  - `ProjectWorkspace` (`__tablename__ = "projects"`): Stores Claude Projects (`id` UUIDv7, `user_id`, `name`, `description`, `icon`, `color`, `custom_instructions`, `file_ids` JSONB list of scoped UUIDv7 storage files).
- **Prompts & Skills Subsystem (`BE/app/prompts/`)**:
  - Externalized Markdown (`.md`) system prompts loaded dynamically via `load_prompt(prompt_path, **kwargs)` and `load_builtin_skills()` (`BE/app/prompts/loader.py`) with YAML frontmatter parsing and `mtime`-based hot reload for all-round agent **Dol**:
    - `coordinator_system.md` (v5.0): Core instructions for agent **Dol** with 4-Mode Intent Routing, strict Zero-Tool-Enumeration directives (internal tool names completely removed from prompt text to prevent leaks and desync), Universal Ethics & Legal Compliance guardrails, and **Artifacts XML Protocol** (`<artifact id="..." type="html|svg|mermaid|markdown|code" title="..." language="...">...</artifact>`).
    - `title_generator.md` & `prompt_improver.md` (v3.0): Prompts for automatic 3–6 word AI conversation title generation and 1-click Prompt Improver (`POST /api/chat/enhance-prompt`) tailored for Dol with structured goal-anchoring, anti-drift constraints, and guardrail integrity.
    - `skills/*.md`: 6 built-in Skills (`deep_research.md`, `code_architect.md`, `data_analyst.md`, `doc_auditor.md`, `creative_writer.md`, `chief_of_staff.md`) invokable via `/slug` slash commands or the Skills Picker, operating as specialized Dol execution modes.
    - `security_guardrail.md` (v3.0): Enterprise-grade multi-vector Input Security & Safety Guardrail defending Dol against prompt injections, jailbreaks (DAN, delimiter attacks, obfuscations), system/tool extraction probing, and illegal/harmful activities.
    - `subagents/document_analyst.md` (v4.0): Deep document analysis subagent prompt for Dol (`document_analyst`) with abstract operational directives (no raw tool names).
    - `vision_caption.md`: Vision LLM auto-captioning and keyword tagging prompt.
- **Agent Subsystem (`BE/app/agent/`)**:
  - `decision_service.py` (`BE/app/services/decision_service.py`): High-speed probabilistic classification engine utilizing Google AI Studio's **Gemini Decisions API** (`gemini-decision-1` via `POST https://generativelanguage.googleapis.com/v1beta/decisions`, free tier: 10,000 RPD, 0 output tokens). Powers 4 mission-critical agent workflows:
    1. **Zero-Token Prompt Injection & Security Guardrail (`acheck_prompt_safety`)**: Evaluates input safety probabilistically (`noul` boolean condition) in sub-second time without generative text overhead or JSON parse failures, with transparent fail-safe fallback to active LLM.
    2. **Document Relevance Grading (`grade_document_chunks_sync`, `agrade_document_chunks`)**: Adds a dedicated post-retrieval / post-reranking grading step that evaluates all retrieved passages in a single batch request, filtering out low-relevance noise (`noul < 0.50`) and tagging passages with `relevance_grade="relevant"` (with fail-open preservation of the best marginal chunk).
    3. **Long-Term Memory Auto-Detection (`adetect_and_extract_memory`)**: Automatically scans user chat turns in the background for durable personal facts, identity, preferences, or project rules (`noul >= 0.70`), classifying them into categories (`fact`, `preference`, `project`) and persisting them via `save_user_memory`.
    4. **Dynamic Tool Pruning (`aprune_tools_for_query`)**: Evaluates user query intent against 5 tool categories (`rag_storage`, `web_research`, `memory_tasks`, `utilities`, `personal_services`) in a single forward pass, pruning unneeded tool definitions before graph compilation to cut prompt token bloat and prevent model tool hallucinations (while safely preserving RAG tools when files are attached).
  - `graph.py`: Main LangGraph agent state machine (`check_prompt_injection` using the user's dynamic active LLM → `inject_daily_context` → `execute_agent`) loading instructions from `BE/app/prompts/`, injecting dynamic runtime context (`<daily_runtime_context>` with current local time, saved user memories, and pending tasks), enabling all 5 `deepagents` built-in tools (`write_todos`, `write_file`, `read_file`, `ls`, `edit_file`) with filesystem operations bound to the isolated per-user sandbox workspace (`sandbox_tools.py`), and propagating `RunnableConfig` (including `configurable.selected_file_ids` and Langfuse callbacks) to subagents via `create_traced_task_tool`.
  - `context_optimizer.py`: Zero-LLM context optimization engine:
    - **Multimodal Message Sanitization, Normalization & Security Quarantining**: Normalizes conversational turns, validates non-empty text/multimodal blocks, merges consecutive turns cleanly, preserves `image_url` multimodal payloads for vision analysis, and **automatically quarantines adversarial turn pairs** (purging both the prompt injection attempt and the security refusal warning from context history) so that subsequent turns resume completely unpolluted with zero multi-turn context poisoning or false-positive merging.
    - **Sliding History Window & Prior Image Pruning (`prune_older_image_blocks` in `trim_chat_history`)**: Keeps full base64 data URLs for the active turn while automatically pruning large base64 image data URLs in earlier turns to lightweight text placeholders (`[Attached image from prior turn (already inspected)]`), eliminating token/context explosion across multi-turn sessions.
    - **Turn-Aware Tool Message Pruning & Retrieval Layout**: Strictly turn-based compaction without `keep_last_n_tools` limits. Preserves 100% of tool outputs in recent conversational turns (`keep_recent_turns=1` protecting all tool messages in the active turn demarcated by the latest `HumanMessage`) so the agent maintains uninterrupted access to all search results, document chunks, and todo updates; folds lengthy intermediate tool outputs (`>300` chars) strictly from older turns while preserving unpruned raw content in `additional_kwargs["full_content"]` and `_PRUNED_TOOL_CACHE`, accessible on demand via `get_pruned_tool_detail`; token-efficient XML formatting (`<passage id="1" file_id="..." file="..." chunk="0" score="...">`), and Lost-in-the-Middle reordering.
  - `tools/` (`BE/app/agent/tools/`): Domain-separated package exposing **18 catalog tools** (6 UUIDv7-based Multimodal RAG tools enforcing **Strict Out-of-Band Per-Turn File Scoping** via `RunnableConfig["configurable"]["selected_file_ids"]` with `strict_empty_file_scope=True` by default and multi-tenant `user_id` isolation + 12 Daily Personal & Sandbox Agent tools) alongside the **5 `deepagents` built-in tools** (`write_todos`, `ls`, `read_file`, `write_file`, `edit_file`):
    - `scope.py`: Per-turn file scope extraction (`get_turn_file_scope`, `get_turn_user_id`), UUIDv7 validation, and multi-tenant ownership helpers.
    - `sandbox_tools.py`: Isolated per-user sandbox workspace (`get_user_sandbox_dir`, `_resolve_sandbox_path`) binding `deepagents` built-in tools (`sandbox_ls`, `sandbox_read_file`, `sandbox_write_file`, `sandbox_edit_file`) with strict path-traversal/symlink jails and providing `execute_python` (jailed subprocess with `sys.addaudithook`, AST validation, scrubbed env vars, and timeouts).
    - **Workspace UUIDv7 File & Image Tools (`document_tools.py`, `image_tools.py`)**:
      1. `list_indexed_documents(file_type_filter, status_filter)`: Lists only the files explicitly selected in the current turn's `selected_file_ids` (and owned by `user_id`) with their `file_id` (UUIDv7), `filename`, `file_type`, `chunk_count`, dimensions, caption, and metadata; returns `"No files found in the storage."` when `selected_file_ids` is empty.
      2. `search_documents(query, top_k)`: 5-stage SOTA hybrid retrieval automatically scoped to all active files in the current conversation turn (`selected_file_ids`), requiring no file names or identifiers from the LLM, with synchronous `StorageFile.extracted_metadata` / `ocr_text` / `caption` keyword fallback when background PGVector indexing is still in progress.
      3. `get_document_chunks(file_id, limit, offset)`: Sequential passage reader by `file_id` (UUIDv7) enforcing current turn file access control and `user_id` ownership, falling back to synchronously extracted text if PGVector chunks are not yet written.
      4. `search_similar_images(reference_image_id_or_key, file_ids, top_k)`: Visual image-to-image similarity search in PGVector `images` collection using OpenCLIP `ViT-L-14` (768-dim) excluding the reference image itself, scoped to allowed candidate files or searching all user images when turn scope only contains the reference attachment (enforcing multi-tenant `user_id` isolation).
      5. `search_images_by_text(query, file_ids, top_k)`: Cross-modal text-to-image search using CLIP `ViT-L-14` text encoder + `documents` caption/OCR search scoped to user images or explicitly selected files.
      6. `inspect_image(image_id_or_key, question)`: Loads raw image bytes from MinIO (verifying turn access for storage `file_id`s while allowing ephemeral `chat-temp/...` attachments) and invokes the multimodal Vision LLM.
    - **Daily Personal & Sandbox Agent Tools (`web_tools.py`, `calculator_tool.py`, `sandbox_tools.py`, `personal_tools.py`, `catalog.py`)**:
      7. `get_current_time(timezone_str)`: Current ISO timestamp, date, time, day of week, and week number in any IANA timezone (default `Asia/Ho_Chi_Minh`).
      8. `get_weather(city)`: Live weather conditions and 3-day forecast (`WeatherAPI.com` with automatic zero-key fallback to `Open-Meteo`).
      9. `search_web(query, max_results, provider)`: Live web search with multi-tier provider fallback (`Brave Search API` -> `Tavily` -> `DuckDuckGo` -> Wikipedia fallback). Supports explicit provider routing (`auto`, `brave`, `tavily`, `duckduckgo`, `wikipedia`).
      10. `read_webpage(url, max_chars, extractor)`: Clean Markdown/text extraction with dynamic JavaScript & SPA rendering (`Crawl4AI` headless browser -> `Jina Reader` -> direct HTTP HTML parser fallback). Supports explicit extractor routing (`auto`, `crawl4ai`, `jina`, `http`).
      11. `get_youtube_transcript(video_url_or_id, languages)`: Extracts subtitles/transcript and metadata from YouTube URLs or video IDs.
      12. `python_calculator(expression_or_code)`: AST-validated sandboxed Python math, statistics, and date calculator.
      13. `execute_python(code, file_path, timeout_seconds)`: Executes Python code or script files inside the isolated per-user sandbox workspace (`sys.addaudithook` filesystem/network/process jail, AST validation, scrubbed env vars), interoperating directly with files managed by `ls`, `read_file`, `write_file`, and `edit_file`.
      14. `save_memory(content, category, importance)`: Saves persistent long-term user memories to PostgreSQL (`user_memories`) with deduplication.
      15. `search_memories(query, category, limit)`: Searches or lists saved user memories from PostgreSQL.
      16. `delete_memory(memory_id)`: Deletes a saved user memory by UUIDv7 `memory_id`.
      17. `manage_daily_tasks(action, title, description, task_id, status, priority, due_date)`: Personal task & reminder manager (`list`, `add`, `update`, `complete`, `delete`) backed by PostgreSQL (`daily_tasks`).
      18. `generate_daily_briefing(city, timezone_str)`: Aggregates current time, live weather + 3-day forecast, pending tasks, and user memories into a single Morning/Daily Briefing.
- **Services & Routers (`BE/app/services/`, `BE/app/routers/`, `BE/app/schemas/`)**:
  - **Domain Services (`BE/app/services/`)**:
    - `llm_provider_service.py`: Centralized LangChain multi-provider management (10 providers: OpenAI, Anthropic, Google Gemini, Groq, Mistral, Ollama, DeepSeek, OpenRouter, Together AI, Custom OpenAI). Handles dynamic model catalog querying (`fetch_provider_models`), per-user LangChain model construction (`build_user_langchain_model`), user configuration persistence, and secure API key masking (`mask_api_key`).
    - `auth_service.py`: Default user seeding, user management, and model entitlement computation (`get_authorized_models_for_user`).
    - `workspace_service.py`: Claude Writing Styles (`RESPONSE_STYLES`), dynamic skill resolution (`get_all_skills_Async`, `build_skills_system_addendum`), and Project custom instructions (`get_project_system_addendum`).
    - `mcp_service.py`: User-managed Model Context Protocol (MCP) servers service: discovering remote tools (`fetch_mcp_tools` via SSE/HTTP/stdio), calling remote tools (`call_mcp_tool`), wrapping tools into LangChain `StructuredTool` instances (`get_user_dynamic_mcp_tools`), database CRUD, and graph cache invalidation.
    - `nango_service.py`: Self-hosted Nango (100% Open-Source) integration service: manages multi-tenant OAuth connection initiation (`initiate_user_connection`), activation & verification (`verify_and_activate_connection`), revocation (`disconnect_user_account`), and dynamic injection of LangChain personal tools (`get_user_personal_tools`) dispatched out-of-process to the dedicated `nango-mcp` microservice (port 8005) with Zero-Leakage `Connection-Id: {user_id}` and local fallback.
    - `chat_stream_service.py`: WebSocket/SSE LangGraph execution with per-user dynamic graph compilation and LLM resolution, **Dual-Mode Multimodal Vision Handling** (loads and auto-downscales attached images >2048px or >2MB with Pillow LANCZOS JPEG compression to embed direct LangChain `image_url` data URLs into `HumanMessage` for 1-turn direct vision responses, with automatic graceful fallback to text-only + `inspect_image` tool if the model lacks vision capability), dynamic attachment context notes, semantic cache lookup/store, **Granular Langfuse Observability** (`@observe(name="chat_turn")` root trace capturing full user input query, assistant output, model tags, metadata, and per-tool execution spans with input args and outputs for both MCP tools and sandboxed code execution), and background AI title generation.
    - `document_service.py`, `file_storage.py`, `clip_client.py`, `mq_producer_service.py`, `semantic_cache.py`, `registry.py`.
  - **Routers (`BE/app/routers/`)**:
    - `user_router.py`: User-facing LLM Provider & Model settings endpoints (`GET /api/user/llm-settings/providers`, `GET /api/user/llm-settings`, `POST /api/user/llm-settings/fetch-models`, `PUT /api/user/llm-settings`, `DELETE /api/user/llm-settings`).
    - `mcp_router.py`: User-facing MCP Servers management endpoints (`GET /api/user/mcp-servers`, `POST /api/user/mcp-servers`, `POST /api/user/mcp-servers/test`, `GET /api/user/mcp-servers/{id}`, `PUT /api/user/mcp-servers/{id}`, `DELETE /api/user/mcp-servers/{id}`, `POST /api/user/mcp-servers/{id}/sync`, `PATCH /api/user/mcp-servers/{id}/toggle`, `PATCH /api/user/mcp-servers/{id}/tools/{tool_name}/toggle`).
    - `connected_accounts_router.py`: User-facing Connected Accounts management endpoints (`GET /api/accounts/integrations`, `POST /api/accounts/{app_name}/connect`, `POST /api/accounts/{app_name}/verify`, `DELETE /api/accounts/{app_name}`).
    - `document_router.py`: Exposes `/api/files` (and `/api/documents` aliases) for 50MB multi-format uploads, synchronous thumbnail/preview extraction, content/thumbnail streaming, chat attachments, and deletion.
    - `memory_router.py`: Exposes `/api/memories` & `/api/tasks` (`GET`, `POST`, `PATCH`, `DELETE`).
    - `auth_router.py`: Zero-Trust Dual-Token authentication (`/api/auth/register`, `/api/auth/login` with `remember_me`, `/api/auth/refresh`, `/api/auth/logout`, `/api/auth/logout-all`, `/api/auth/me`, `PATCH /api/auth/profile`, `/api/auth/sessions`, `/api/auth/change-password`, `/api/auth/forgot-password`, `/api/auth/reset-password`).
    - `admin_router.py`: Enterprise Admin Console endpoints (`/api/admin/users` with LLM provider/key monitoring, `GET /api/admin/users/{user_id}/api-key` with key reveal, `/api/admin/overview`, `/api/admin/tools`, `/api/admin/skills`).
    - `workspace_router.py`: Claude Capabilities, Skills, Projects, Chat Threads, Title Generator, and Prompt Enhancer (`/api/capabilities`, `/api/skills`, `/api/projects`, `/api/chat/threads`, `/api/chat/generate-title`, `/api/chat/enhance-prompt`).
    - `chat_router.py`: Slimmed WebSocket (`/ws/chat`) and REST (`/api/chat`) streaming endpoints delegating to `chat_stream_service.py` with strict `is_llm_api_key_configured(user_id)` gatekeeping.
    - `webhook_router.py`: HMAC-SHA256 task-complete webhook receiver from background Kafka workers.
    - Liveness probe endpoint directly registered on FastAPI application: `GET /health` → `{"status": "ok"}` (no-auth, used by both `docker-compose.yml` and `docker-compose.mac.yml` healthchecks).

### Frontend Architecture (`FE/`)
- **Stack**: React 19, TypeScript 5.8, Vite 6, Tailwind CSS v4, Express 4 server (`server.ts` proxying `/api/auth/*`, `/api/user/*`, `/api/admin/*`, `/api/capabilities`, `/api/skills/*`, `/api/projects/*`, `/api/chat/*`, `/api/files/*`, `/api/documents/*`, `/api/memories/*`, `/api/tasks/*`, and WebSocket `/ws` traffic to FastAPI).
- **Design System (Claude Web `claude.ai` + Enterprise Admin Console)**:
  - Warm Parchment canvas (`#F5F4ED`) with full Dark Mode (`#171615`) toggle, Warm Sand sidebar rail (`#EAE4D3`) and user bubbles (`#E5E0D6`), Terracotta brand accent (`#C96442`), and 3-tier typography (`Source Serif 4` for assistant prose & headings, `Inter` for UI controls & user inputs, `JetBrains Mono` for code & UUIDv7 metadata).
- **Core Modules & Components**:
  - `api/` (`userApi.ts`, `adminApi.ts`, `workspaceApi.ts`, `connectedAccountsApi.ts`, `index.ts`): Typed frontend API client layer for User LLM Settings, Admin Console, Capabilities, Storage Files, Connected Accounts (Nango OAuth), Chat Threads, and AI Title/Prompt utilities.
  - `authClient.ts`: In-memory JWT access token store (`getAccessToken`, `setAccessToken`, `clearAccessToken`), silent token refresh via `HttpOnly` refresh cookie (`refreshAccessToken`), strict browser cookie enforcement (`X-Browser-Session: 1`), and automatic `window.fetch` interceptor (`installAuthFetchInterceptor`) for `Authorization: Bearer` header injection, 401 silent retry, and instant redirect to `LoginScreen` on cookie deletion/expiration.
  - `App.tsx`: Central state orchestrator with Zero-Trust auth gate, WebSocket streaming client with explicit in-frame auth handshake (`{ type: "auth", token }`, token never leaked in URL), non-blocking Toast notification system, optimized 15s visibility-aware document polling, and optimized artifact extraction memoization.
  - `LoginScreen.tsx`: Mandatory Zero-Trust Claude editorial Login, Self-Registration & Account Recovery UI with Dark Mode toggle, Remember Me (14-day persistent vs session cookie), Caps Lock detection, Forgot/Reset Password (6-digit OTP), Self-Registration with live password strength meter, mobile touch autoFocus prevention, responsive auto-fit demo accounts grid, and environment-gated demo credentials (`import.meta.env.DEV`).
  - `SettingsModal.tsx`: 5-tab Settings, Account & Security Hub (`Nhà cung cấp AI` with dynamic DB-backed provider dropdown selection with search, host endpoint, live API model fetching & strict dropdown selection; `Tài khoản liên kết` for 1-click self-hosted Nango OAuth connecting Gmail, Google Calendar, Outlook with zero-leakage isolation; `Prompt & Model`; `Hồ sơ (Profile)`; `Bảo mật & Thiết bị` with password change & active device session management).
  - `AdminDashboardModal.tsx` & `components/admin/` (`AdminUsersTab.tsx` with user LLM provider monitoring & API key reveal/copy, `AdminOverviewTab.tsx`): Modular 2-tab Enterprise Admin Console.
  - `ArtifactPanel.tsx`: Split-Screen Claude Artifacts Workspace rendering live sandboxed `HTML/CSS/JS`, `SVG`, `Mermaid`, `Markdown`, and syntax-highlighted `Code` tabs with multi-artifact switcher, Copy, Download, and Fullscreen toggle.
  - `SkillsModal.tsx`, `ProjectsModal.tsx`, `MemoryTasksModal.tsx`, `CommandPaletteModal.tsx`: Modals for browsing/creating Claude Skills (`/slug`), managing Claude Projects (custom instructions + scoped UUIDv7 files), managing Personal Memories & Daily Tasks, and `Cmd/Ctrl + K` global Command Palette.
  - `FileStorageModal.tsx` & `DocumentChunksModal.tsx`: Unified Project Knowledge & File Storage Manager modal with category tabs (`All`, `Docs`, `Images`, `Code`, `Sheets & Slides`), multi-file drag-and-drop upload, UUIDv7 copy badge, chat scope checkboxes, an **Extracted Data Inspector** panel, and a dedicated **Document Chunks Inspector & Editor** (`DocumentChunksModal.tsx`). Users can inspect all indexed chunks for any document, search/filter chunks by keyword, toggle between child chunks and expanded parent context, and edit chunk text directly with synchronous embedding re-computation (`GET /api/files/{file_id}/chunks` and `PUT /api/files/{file_id}/chunks/{chunk_id}`) to maintain vector index integrity. Chunk lookup and listing queries isolate strictly by UUIDv7 `file_id` (with legacy filename fallback only if no `file_id` matches exist) to prevent chunk index collision across multiple uploads sharing the same filename, and `index_worker` performs pre-indexing vector cleanup on re-indexing.
  - `ChatArea.tsx` & `components/chat/` (`ChatHeader.tsx`, `ChatComposer.tsx`, `ChatMessageItem.tsx`, `ChatEmptyState.tsx`, `attachmentUtils.tsx`): Modular two-mode Claude Web layout featuring per-key authorized Model Picker, Extended Thinking / Reasoning toggle (`Brain` icon with clean "Reasoning" label), TTS Read Aloud (`Volume2` audio playback on assistant messages via `/api/voice/synthesize`), interactive 17-tool "Search & Tools" popover (`SlidersHorizontal`), `/` Slash Command autocomplete menu, AI Prompt Improver (`Wand2`), Voice Dictation (`Mic`), interactive Thread Header Menu with inline accessible renaming, mobile-responsive horizontally scrollable toolbar, viewport-bounded popovers, and delayed download cleanup.
  - `Sidebar.tsx`: Collapsible Claude Web navigation rail with chat search filter, accurate project filtering, expandable document list, standard Tailwind sizing (`w-72`), accessibility `aria-label` attributes on icon controls, `Starred` and `Recents` sections, `Projects`, `Skills & Commands`, `Memories & Tasks`, `Files & Knowledge`, `Admin Console`, and API Key identity footer with theme toggle and key switcher.
  - `AgentProcessPanel.tsx` (in `components/chat/`), `ToolCallBadge.tsx`, `ThinkingPanel.tsx`, `ToolCallGroup.tsx`: Unified chronological Agent Reasoning & Actions Process panel (Claude 3.7 / o1 / Cursor timeline style) seamlessly grouping interleaved thinking phases and tool calls (`AgentStep`: `thinking` -> `tool_call` -> `thinking` -> ...) under a single collapsible accordion with live execution timers, auto-expand during active reasoning, auto-collapse upon prose stream arrival, and backward compatibility for legacy messages.
  - `MarkdownRenderer.tsx` & `CitationInspectorModal.tsx`: Renders editorial serif prose, dark warm code blocks (`#191918`) with **"Open in Artifact"** buttons, inline `<artifact>` cards, storage images (`/api/files/{file_id}/content`), and interactive inline citation badges (`[1]`, `[2]`). Citations are mapped flexibly by numeric ID, string ID, `chunk_id`, and 1-based sequential index. Clicking any citation badge or footer source pill opens `CitationInspectorModal` mounted to `document.body` via `createPortal` (`z-[9999]`), which automatically calls `GET /api/files/chunk/lookup` (or `/api/files/{file_id}/chunks/{chunk_index}`) to fetch the exact chunk text, total chunk count (`Chunk #N / Total`), relevance metrics (`rerank`, `rrf`, `mmr_rank`), previous/next chunk pagination (`ChevronLeft`/`ChevronRight`), and a parent section context toggle (`Layers`).

#### Frontend Routing (`FE/src/routing/`, `react-router@8.5.1`, Node ≥ 22.22)
- **URL is the single source of truth for the open thread**: `/` = new empty chat (no active thread), `/threads/:threadId` = that thread. There is **no `activeSessionId` state** in `App.tsx`; it is derived by `useThreadRoute` (`useMatch('/threads/:threadId')`) and is non-null **only if the id is in the user's loaded thread list**, so unknown/foreign ids never reach thread-scoped APIs.
- **Router setup**: `main.tsx` → `RouterProvider` (`react-router/dom`) with `routing/router.tsx` (`createBrowserRouter(buildRoutes(App))`). `routing/routes.tsx` makes `App` the **single layout route** (children `index` / `threads/:threadId` render `null`, `*` → `<Navigate to="/" replace>`; `errorElement` = `RouteErrorFallback`). Never render `<App/>` from sibling routes — it would remount the app (state, WebSocket, live streams lost). `App` renders `<Outlet/>` in all three branches (auth check, login, app).
- **`useThreadRoute({ sessionIds, status, onMissingThread })`** returns `activeSessionId`, `isResolvingThread`, `goToThread(id, {replace?})`, `goHome({replace?})`, `markThreadDeleted(id)`. Unknown ids redirect to `/` (REPLACE) **only when `threadsStatus === 'ready'`** (deep links survive loading and the login screen); a toast is shown once per id, suppressed for threads deleted in this tab.
- **History conventions**: user-initiated (sidebar `<Link>`, Command Palette, fork, first message creating a thread, upload/pin creating a thread) = PUSH; corrections (unknown id, delete active thread, logout / logout-all) = REPLACE. "New chat" just navigates to `/`; the thread is created on first send (or eagerly via `createAndOpenSession()` when a file must be attached first). Always update `sessions` **before** navigating to a new thread id. Session expiry (`forceExpireToLogin`) keeps the URL so re-login returns to the same thread; explicit logout goes to `/`.
- **Entering a thread** (click, Back/Forward, deep link, reload) runs one effect keyed only on `activeSessionId`: restores per-thread model / thinking / style / skills and closes the artifact panel. `document.title` = `<thread title> · Superpower Assistant`. While `isResolvingThread`, `ChatArea` shows a loading state and sending/uploading is blocked.
- **Thread loading** (`App.tsx`): keyed on `authSession.id` (NOT the `authSession` object, which the auth interceptor replaces on every token refresh). `fetchChatThreads` unwraps the backend `{ threads: [...] }` payload (`normalizeThreadsPayload`; returns `null` on failure). `mergeServerAndLocalThreads` (pure, unit-tested): server wins for title/starred/project/messages; fields the backend does not persist (model, system instruction, temperature, thinking, style, skills, createdAt) come from the local cache; local messages are kept only if they strictly extend the server copy and are newer than server `updatedAt`; local-only threads are kept (not auto-pushed); ordered by latest activity. Forks are now synced to the backend.
- **Sidebar rows** are real `<Link to="/threads/:id">` overlays (`aria-current="page"` when active) with action buttons as siblings (valid HTML), so Cmd/Ctrl/middle-click opens a new tab.
- **Server**: no changes needed — production Express `app.get("*")` and Vite `appType: "spa"` already serve `index.html` for `/threads/*`; assets are absolute (`/assets/...`).
- **Tests**: `cd FE && npm test` (Vitest 5 + jsdom + Testing Library; `src/routing/__tests__/`: paths, merge logic, `useThreadRoute` via `createMemoryRouter` incl. StrictMode / no-remount / Back-Forward, Sidebar links). Docker image uses `node:24-alpine`.
- **Gotcha**: if `npm run dev` fails with `Cannot find module node_modules/.bin/package-*.mjs`, the `tsx` bin shim is a stale copy; reinstall (`rm -rf node_modules && npm ci`) or run `node node_modules/tsx/dist/cli.mjs server.ts`.

---

## Directory Structure
```
chatbot/
├── BE/                            # Backend FastAPI Application
│   ├── app/                       # Application source package
│   │   ├── auth/                  # Zero-Trust Auth & Cryptographic Engine
│   │   │   ├── security.py        # Argon2id password hashing, HS256 JWT, SHA-256 refresh token hashing
│   │   │   └── dependencies.py    # FastAPI dependencies (get_current_user, require_admin)
│   │   ├── agent/                 # LangGraph Agent & Guardrails Engine
│   │   │   ├── graph.py           # LangGraph workflow definition & RunnableConfig propagation
│   │   │   ├── context_optimizer.py # Zero-LLM context optimizations & XML passage layout
│   │   │   ├── llm.py             # LLM provider factory (Anthropic / OpenAI)
│   │   │   ├── security.py        # Security & prompt injection guardrails
│   │   │   └── tools/             # 17 Modular Agent Tools (scope, document, image, web, calculator, personal, catalog)
│   │   ├── models/                # Domain-driven SQLAlchemy ORM Models (auth, storage, workspace, memory)
│   │   ├── prompts/               # Externalized Markdown (.md) System Prompts & Loader
│   │   │   ├── loader.py          # Frontmatter-stripping, mtime-cached Markdown prompt loader
│   │   │   ├── coordinator_system.md # Main Coordinator Agent system instructions
│   │   │   ├── security_guardrail.md # Prompt injection detection instructions
│   │   │   ├── vision_caption.md  # Vision LLM image auto-captioning prompt
│   │   │   ├── skills/            # Built-in Claude Skill Markdown definitions
│   │   │   └── subagents/         # Subagent Markdown prompts (document_analyst.md)
│   │   ├── services/              # Application business logic & service registry
│   │   │   ├── auth_service.py    # User/Key seeding, upstream model sync, model entitlement resolution
│   │   │   ├── workspace_service.py # Writing styles, skills resolution, project system instructions
│   │   │   ├── chat_stream_service.py # WebSocket/SSE LangGraph streaming & attachment formatting
│   │   │   ├── registry.py        # Thread-safe lazy RAG service registry
│   │   │   ├── clip_client.py     # Async HTTP client for OpenCLIP ViT-L-14 service
│   │   │   ├── document_service.py# Unified StorageFile metadata (UUIDv7 CRUD)
│   │   │   ├── mq_producer_service.py # Singleton Kafka message producer
│   │   │   └── file_storage.py    # MinIO S3 object storage service (type-prefixed keys)
│   │   ├── routers/               # Domain FastAPI Routers (auth, admin, workspace, chat, document, memory, webhook)
│   │   ├── schemas/               # Domain Pydantic Schemas (auth, admin, workspace, memory, document, chat, task_messages)
│   │   ├── utils/                 # Utility modules (uuid7.py, hmac_signing.py)
│   │   ├── const.py               # Centralized global constants (auth, seed accounts/keys, models, limits, styles)
│   │   ├── config.py              # Configuration manager & YAML parser
│   │   └── database.py            # SQLAlchemy database sessions
│   ├── alembic/                   # PostgreSQL schema migration scripts (incl. UUIDv7 files & auth/seed data migration)
│   ├── const.py                   # Root-level const module alias (re-exports app.const)
│   ├── graph_rag_config.yaml      # Unified system configuration file
│   ├── main.py                    # FastAPI server entry point
│   └── requirements.txt           # Python dependencies for BE
├── clip-service/                  # OpenCLIP ViT-L-14 Embedding Microservice (768-dim)
│   ├── main.py                    # FastAPI server (/v1/embeddings/image, /v1/embeddings/text, /health)
│   ├── requirements.txt           # open-clip-torch, torch, torchvision, fastapi, pillow
│   └── Dockerfile                 # Container build for CLIP service (port 8002)
├── FE/                            # Frontend Web Application
│   ├── src/                       # React 19 source code
│   │   ├── api/                   # Typed API client services (adminApi.ts, workspaceApi.ts)
│   │   ├── components/            # UI components (AdminDashboardModal, ChatArea, Sidebar, etc.)
│   │   │   ├── admin/             # Modular Admin Console tabs (Users, ApiKeys, Models, Settings, Overview)
│   │   │   └── chat/              # Modular Chat UI components (ChatHeader, ChatComposer, ChatMessageItem, ChatEmptyState, AgentProcessPanel)
│   │   ├── types.ts               # TypeScript interfaces (StorageFileItem, ChatAttachment, Citation)
│   │   └── App.tsx                # Main frontend application component
│   ├── server.ts                  # Express 4 API & WebSocket proxy server
│   ├── package.json               # Node.js dependencies & scripts
│   └── vite.config.ts             # Vite build configuration
├── workers/                       # Kafka Consumer Microservices
│   ├── base_worker.py            # BaseWorker: retry, DLQ, HMAC webhook with UUIDv7 & image metadata
│   ├── index_worker.py           # Unified file + image (CLIP + Vision caption + OCR + thumbnail) consumer
│   ├── delete_worker.py          # Unified PGVector (documents + images) & MinIO deletion consumer
│   ├── dlq_scheduler.py          # DLQ auto-retry scheduler (every 5min)
│   ├── worker_config.py          # WorkerSettings env-based config loader (incl. CLIP_SERVICE_URL)
│   └── Dockerfile                # Multi-stage worker build
├── mq_packages/                   # Message Queue abstraction library
├── RAG_package/                   # Monorepo Workspace Container
└── CLAUDE.md                      # Project architecture & living documentation
```

---

## Setup & Running Demos

### 1. Full Stack Deployment (Docker Compose - Recommended)

#### Khởi chạy nhanh tự động phát hiện hệ điều hành (macOS / Linux):
```bash
./run.sh -d
```
Script `run.sh` sẽ tự động:
- Phát hiện **macOS**: Sử dụng `docker-compose.mac.yml` (chế độ CPU / llama.cpp / torch CPU wheel).
- Phát hiện **Linux có GPU NVIDIA**: Sử dụng `docker-compose.yml` (chế độ CUDA 12.4 / vLLM / torch CUDA wheel).

#### Khởi chạy thủ công theo từng môi trường:

##### Linux with NVIDIA GPU (CUDA Acceleration):
Yêu cầu host đã cài NVIDIA Driver và `nvidia-container-toolkit` (`docker compose` nhận GPU qua NVIDIA Container Runtime).
- `docker-compose.yml` được cấu hình toàn diện cho **CUDA**:
  - `embedding` & `paddleocr`: vLLM engine chạy trên GPU (`deploy.resources.reservations.devices`).
  - `clip-service` & `voice-service`: PyTorch build với `TORCH_INDEX_URL` (mặc định CUDA 12.4 `https://download.pytorch.org/whl/cu124`) và cấp phát GPU devices.
  - `PADDLE_OCR_GPU_MEM` (0.70) & `EMBEDDING_GPU_MEM` (0.15) có thể tinh chỉnh trực tiếp qua `.env` để phù hợp với dung lượng VRAM của card đồ họa.
```bash
cp .env.docker.example .env
# Edit .env để cài đặt API keys và tùy chỉnh VRAM / CUDA nếu cần
docker compose up --build -d
```

##### macOS (Apple Silicon / Intel Mac without NVIDIA GPU):
- `docker-compose.mac.yml` được cấu hình độc lập hoàn toàn cho **CPU & Apple Silicon**:
  - Tự động ghim `TORCH_INDEX_URL: https://download.pytorch.org/whl/cpu` trong build args (tránh xung đột khi dùng chung `.env` có cấu hình CUDA).
  - `embedding`: Sử dụng `ghcr.io/ggml-org/llama.cpp:server` với model GGUF `nomic-embed-text-v1.5.f16.gguf` tối ưu hóa cho CPU.
  - `voice-service`: Chạy `faster-whisper` chế độ `int8` CPU và `OmniVoice` trên CPU.
```bash
docker compose -f docker-compose.mac.yml up --build -d
```

### 2. Local Development Setup

#### Infrastructure Setup (Docker Databases, CLIP Service, Message Queue & Observability)
```bash
docker compose up postgres minio kafka kafka-init clip-service langfuse -d
```

- **CLIP Service (OpenCLIP ViT-L-14 on Port 8084)**:
  - Health check: `http://clip-service:8084/health`
- **Backend Server (FastAPI on Port 8000)**:
  ```bash
  cd BE
  uv run alembic upgrade head
  uv run python main.py
  ```
  *Note*: Backend binds to `SERVER_HOST=0.0.0.0` (all network interfaces) and permits all cross-origin requests (`CORS_ORIGINS=*`) by default, enabling access from any external host or LAN machine with credential support.
- **Frontend Application (Express / Vite on Port 3000)**:
  ```bash
  cd FE
  cp .env.example .env
  npm run dev
  ```
  *Note*: Vite dev server and Express proxy listen on `0.0.0.0:3000` with `allowedHosts: true` and wildcard CORS headers so other devices on the LAN can connect directly. Uses universal `safeRandomUUID()` fallback in `App.tsx` to ensure chat and session UUID generation works in non-secure contexts (HTTP via LAN IP) where `window.crypto.randomUUID` is blocked by browsers.
- **Worker Processes (requires Kafka & CLIP service running)**:
  ```bash
  python -m workers.index_worker
  python -m workers.delete_worker
  python -m workers.dlq_scheduler
  ```


---

## Testing Gotchas

### pytest hangs locally (without Docker)

The full test suite **hangs indefinitely** when run locally without the Docker stack because:

1. **`LANGFUSE_ENABLED=true`** in `BE/.env` → Langfuse SDK starts a background TCP thread to `langfuse:3000`. The hostname `langfuse` resolves via local DNS to your Docker host IP. If Docker is not running, the socket stays in `SYN_SENT` forever.
2. **`PG_HOST=postgres`** → resolves similarly. `app/database.py` calls `create_engine()` at module level; the first actual DB query hangs.

**Safe way to run tests locally:**

```bash
# Run only tests that don't need DB or Langfuse:
cd /Users/si/Documents/Self_Project/chatbot
LANGFUSE_ENABLED=false uv run --directory BE pytest \
  tests/test_message_sanitizer.py \
  tests/test_prompt_injection_guard.py \
  tests/test_sync_async_fixes.py \
  -v

# Tests requiring DB (test_per_turn_file_scope, test_user_llm_provider, test_zero_trust_auth, etc.)
# must be run inside Docker or with a live PostgreSQL instance.

# Full suite: only run with Docker stack up
docker compose up -d  # then:
LANGFUSE_ENABLED=false uv run --directory BE pytest tests/ -v
```

**Tests that hang without infrastructure:**
- `test_zero_trust_auth.py` — imports `app.main` → triggers DB engine init
- `test_per_turn_file_scope.py` — uses `SessionLocal` directly
- `test_user_llm_provider.py` — uses `SessionLocal` directly
- `test_chat_router_langfuse.py` — Langfuse SDK init
- `test_langfuse_service.py` — Langfuse SDK init (run with `LANGFUSE_ENABLED=false`)

---

## WebSocket & Chat Concurrency Protections
- **Mutex Guard in `handleSendMessage` (`FE/src/App.tsx`)**: Uses `isSendingMessageRef` to synchronously prevent race condition double-invocations before async token validation finishes.
- **Vietnamese IME & Send Debounce (`FE/src/components/chat/ChatComposer.tsx`)**: Gated with `e.nativeEvent.isComposing` to prevent composition Enter triggers; 450ms safety cooldown on the Stop button prevents accidental clicks from rapid mouse double-clicks on the Send button.
- **Intelligent Stream Auto-Scroll & User Detach (`FE/src/components/ChatArea.tsx`, `FE/src/components/ThinkingPanel.tsx`)**: Auto-scroll pins to the bottom during live LLM streaming only while the user is at the bottom (`isAutoScrollActiveRef = true`). The instant the user scrolls up (via mouse wheel `deltaY < 0`, touch swipe down, or scrollbar drag `scrollTop < lastScrollTop`), auto-scroll detaches immediately and renders the floating `ArrowDown` "Scroll to bottom" button without rubber-banding or interrupting the user's reading. Re-attaches smoothly when user reaches the bottom or clicks the down arrow. Instant scroll (`scrollTop = scrollHeight`) is used during token chunks to eliminate browser smooth-scroll animation fighting.
- **Task Preemption Supereeding (`BE/app/routers/chat_router.py`, `BE/app/services/chat_stream_service.py`)**: When a session task is superseded by a newer message, `_superseded = True` suppresses spurious `{"type": "cancelled"}` frames. All stream frames explicitly tag `session_id`.
- **Smart Auto Thinking Panel (`FE/src/components/ThinkingPanel.tsx`)**: Streams reasoning in real-time in a dedicated card with elapsed timer; auto-expands while thinking tokens arrive and auto-collapses when prose answer starts; supports manual expand/collapse toggle and clipboard copy.
- **Dual Thinking Modes & LangChain Parameter Disabling (`FE/src/components/chat/ChatComposer.tsx`, `BE/app/agent/llm.py`, `RAG_package/packages/llm-utils-llm/src/llm_utils_llm/factories/llm_factory.py`)**:
  - UI supports 2 clear modes: 🧠 **Thinking** (Bật) vs ⚡ **Không thinking** (Tắt) with per-session synchronization (`session.thinkingMode`).
  - LangChain ChatModels receive native parameters to directly enable or disable thinking:
    - **Google Gemini** (`ChatGoogleGenerativeAI`): `thinking_budget=0` to completely disable thinking; `thinking_budget=2048` when enabled.
    - **Anthropic Claude** (`ChatAnthropic`): `thinking=None` (omitted) when disabled (allowing normal temperature); `thinking={"type": "enabled", "budget_tokens": 2048}` with `temperature=1.0` when enabled.
    - **Ollama** (`ChatOllama`): `reasoning=False` when disabled; `reasoning=True` when enabled.
    - **OpenAI & DeepSeek** (`ChatOpenAI`): `reasoning_effort="low"` or `extra_body={"thinking": {"type": "disabled"}}` when disabled; `"medium"` or `{"type": "enabled"}` when enabled.
  - Stream events strictly suppress `thinking_delta` when `thinking_mode=False` to ensure clean, instant responses without any thinking latency or residual thinking panels.
- **LangChain Reasoning Preservation & Splitter (`BE/app/agent/patch_langchain.py`, `BE/app/services/chat_stream_service.py`)**: Patches `langchain_openai._convert_delta_to_message_chunk`, `_convert_dict_to_message`, and `langchain_groq` to prevent discarding `reasoning_content` and `reasoning` keys into `AIMessageChunk.additional_kwargs`. `ThinkingTagSplitter` supports both `<thinking>...</thinking>` and `<think>...</think>` tags (DeepSeek-R1 / QwQ) across streaming boundaries.

---

## File Storage & Two-Tier Scoping (Global Files vs Thread Files)
- **MinIO Bucket Default**: Standardized to `documents` via `DEFAULT_MINIO_BUCKET` in `BE/app/const.py`, fallback in `BE/app/config.py`, `minio.bucket` in `graph_rag_config.yaml`, and `MINIO_BUCKET: ${MINIO_BUCKET:-documents}` across `docker-compose.yml`, `docker-compose.mac.yml`, and `.env*`.
- **Two-Tier File Scoping (`BE/app/services/thread_file_service.py`, `BE/app/agent/tools/scope.py`, `mcp-server/tools/scope.py`)**:
  - **Global Files (`scope_type='global'`)**: Uploaded via `POST /api/files/upload` (`FileStorageModal` / Sidebar), visible in `GET /api/files?scope=global`, selectable per-turn via `selected_file_ids` across any thread, and optionally pinnable to specific threads via `POST /api/chat/threads/{thread_id}/files`.
  - **Thread Files (`scope_type='thread'`, `thread_id`)**: Uploaded from inside a thread via `POST /api/files/chat-attachment` with `thread_id` (`ChatComposer` attachment / drag-drop / paste or inline `ThreadFilesPanel.tsx`). Strictly isolated to their owning `thread_id` (max `10` files/thread); users toggle `is_active` via `PATCH /api/chat/threads/{thread_id}/files/{file_id}`.
  - **Zero-Trust Turn Scope & Cascade Delete**: `resolve_turn_file_scope` in `chat_stream_service.py` strips cross-thread and deactivated thread files while merging active thread files into `selected_file_ids` (and forwarding `thread_file_ids` via `mcp_client.py` to `mcp-server`). Deleting a thread (`DELETE /api/chat/threads/{thread_id}`) or removing a thread-scoped file (`DELETE /api/chat/threads/{thread_id}/files/{file_id}`) marks thread-scoped `StorageFile` records as `deleting` and dispatches Kafka deletion tasks (`send_delete_task` to `document.delete`, with MinIO fallback if Kafka is offline) while leaving pinned Global files intact.
- **UI File Picker Trigger**: File inputs (`type="file"`) must use explicit `ref.current?.click()` on a `<button type="button">` control rather than nesting `display: none` inputs inside `<label>` without `htmlFor`, guaranteeing consistent OS native file picker activation across desktop browsers.

---

## Connected Accounts & Nango Integration
- **Architecture**: Self-hosted Nango (`nango-server`, ports `3003` API & `3009` Connect UI) + dedicated `nango-mcp` (port `8005`).
- **Nango Connect Flow**:
  1. Frontend calls `POST /api/accounts/{provider}/connect` (proxied via Express `server.ts` to backend).
  2. Backend calls Nango API `POST /connect/sessions` using internal network address (`http://nango-server:3003`) with payload `{"end_user": {"id": user_id}, "allowed_integrations": [provider_key]}`.
  3. Nango returns a `session_token` (e.g., `nango_connect_session_...`) and backend returns public connect URL `http://localhost:3009/?session_token=...&apiURL=http://localhost:3003`.
     - **Critical Self-Hosted Parameter (`apiURL`)**: The Nango Connect UI (`http://localhost:3009`) defaults its internal API endpoint to cloud `https://api.nango.dev` unless explicitly supplied via `apiURL` query parameter. Without `apiURL={public_server_url}`, the UI sends session verification to cloud Nango, receives HTTP 401, and displays *"Your session has expired, please refresh the modal"*. Both `nango_service.py` and `ConnectedAccountsTab.tsx` enforce `apiURL` in the consent URL.
  4. Frontend synchronously opens popup on click and navigates to the returned `session_token` URL to initiate provider OAuth consent.
- **Zero-Leakage Multi-Tenancy**: All connections and token operations are scoped strictly by `user_id` as `connection_id`.

---

## Voice Service & Audio Pipeline (STT & TTS)
- **Architecture**:
  - Microservice `voice-service/` running on port `8086` (`graph_rag_voice_service` container).
  - STT: `Systran/faster-whisper-medium` (`faster-whisper`), running non-blocking in thread pool via `asyncio.to_thread`.
  - TTS: `k2-fsa/OmniVoice` (0.6B Multilingual Zero-Shot TTS with Flow Matching), generating 24kHz 16-bit PCM WAV. Language code for Vietnamese is `'vi'` (NOT `'vie'`).
  - Cache: Docker volume `voice_model_cache` mapped to `/root/.cache` caches both model weights (~1.5GB Whisper + ~2.5GB OmniVoice) across container restarts.
- **Backend (`BE/`)**:
  - `BE/app/services/voice_service_client.py`: Non-blocking HTTP client with sentence-boundary chunking (`split_into_sentences`, `stream_sentence_chunks`).
  - `BE/app/routers/voice_router.py`: Authenticated Zero-Trust endpoints `/api/voice/transcribe`, `/api/voice/synthesize`, `/api/voice/health`.
- **Frontend Proxy Gotcha (`FE/server.ts`)**:
  - `express.json()` middleware will consume the request body stream and cause generic `http-proxy-middleware` or downstream forwarding to hang on multipart file uploads (`/api/voice/transcribe`) and JSON POST calls if not handled properly.
  - `/api/voice/transcribe` must be mounted **before** `express.json()` using `proxyMultipartUpload("/api/voice/transcribe")`.
  - `/api/voice/synthesize` is handled by an explicit handler forwarding `JSON.stringify(req.body)` to backend and streaming binary `audio/wav` (`arrayBuffer`) back to the client.
- **Frontend Capture & Playback**:
  - STT Mic button (`ChatComposer.tsx`): Uses HTML5 `navigator.mediaDevices.getUserMedia` + `MediaRecorder` recording real audio chunks into `Blob([audio/webm])` and POSTing as multipart form-data `file` to `/api/voice/transcribe` with `credentials: 'include'`.
  - TTS Button (`ChatMessageItem.tsx`): Fetches `/api/voice/synthesize` with `credentials: 'include'`, creates an `Audio(URL.createObjectURL(blob))`, and manages playing/loading states.

---

## Sandbox Artifacts & Unified Workspace System
- **Sandbox Architecture**:
  - Isolated file sandbox directory located at `/tmp/claude_agent_sandbox/user_{user_id}` inside the backend runtime (`graph_rag_backend`).
  - Tools `write_file`, `edit_file`, and `execute_python` generate and edit files within this isolated sandbox namespace.
- **Backend APIs (`BE/app/routers/chat_router.py`)**:
  - `GET /api/chat/sandbox/files`: Returns list of all workspace files generated by the agent (`file_path`, `filename`, `size`, `modified_at`, `extension`, `download_url`).
  - `GET /api/chat/sandbox/download`: Direct authenticated file download with correct MIME type detection and `Content-Disposition: attachment`.
  - `GET /api/chat/sandbox/file-content`: Returns raw file content for previewing inside ArtifactPanel with lazy-loading.
  - `GET /api/chat/sandbox/download-zip`: Streams an in-memory ZIP archive (`workspace-artifacts.zip`) compressing all files in the user's sandbox directory.
- **Express Proxy (`FE/server.ts`)**:
  - `/api/chat/sandbox/download` and `/api/chat/sandbox/download-zip` are explicitly mapped to the binary streaming proxy handler (preserving `Content-Type`, `Content-Disposition`, and binary chunk streams) to prevent `express.json()` or JSON parser corruption.
- **Unified Frontend Artifact Engine (`FE/src/App.tsx`, `FE/src/components/ArtifactPanel.tsx`, `FE/src/components/ToolCallBadge.tsx`)**:
  - `sessionArtifacts`: Automatically aggregates artifacts from:
    1. `<artifact>` markdown tags in LLM message responses.
    2. Agent tool executions (`write_file`, `edit_file`) in message tool calls.
    3. Live sandbox disk files fetched via `GET /api/chat/sandbox/files`.
  - Auto-open on stream finalization: When the agent finishes creating a file with `write_file` or `edit_file`, the Artifact Drawer automatically opens and focuses on the newly generated file.
  - Quick Tool Actions: Tool badges for `write_file` / `edit_file` feature inline "Artifact" (eye icon) and "Tải về" (download icon) buttons for immediate access.
  - ArtifactPanel Controls: Supports Preview/Code modes, Copy, single file "Tải file", and "Tải tất cả (.zip)" for one-click downloading of the entire workspace bundle.






