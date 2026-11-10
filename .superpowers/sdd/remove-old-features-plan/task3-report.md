# Task 3 Review Report: Rename Stale Global-LLM Settings to `upstream_*` + Fix Callers

## Verdict: APPROVED

All checklist items pass. The diff (b92f569..76dcb93) is correct, complete, and safe.

---

## Checklist Results

### 1. `config.py` ✅
- **Old fields removed**: `llm_provider`, `llm_model`, `llm_temperature`, `llm_max_tokens`, `anthropic_api_key`, `anthropic_api_url`, `openai_api_key`, `openai_api_base` — all deleted from `Settings.__init__`.
- **New `upstream_*` fields present**: `upstream_provider`, `upstream_default_model`, `upstream_temperature`, `upstream_api_key`, `upstream_url` — all added with correct defaults and comments.
- **`get_rag_config()` cleaned**: Dead `llm_config` construction block and `"llm": llm_config` return key both removed. Bonus: `openai_key` variable (now unused) replaced with inline `os.getenv("OPENAI_API_KEY") or "test"` directly where needed.
- **Embeddings fallback updated**: `self._emb_openai_base` initialization correctly updated from `self.openai_api_base` → `self.upstream_url`.

### 2. `auth_service.py` ✅
- `DEFAULT_UPSTREAM_MODELS` import removed from `app.const` import block.
- `get_upstream_base_url()` reads `settings.upstream_url` (was `settings.anthropic_api_url or settings.openai_api_base`).
- `fetch_live_models_from_proxy()` API key fallback updated from `anthropic_api_key`/`openai_api_key` → `upstream_api_key`.
- `provider_type` assignment in model item dict updated from `settings.llm_provider` → `settings.upstream_provider`.

### 3. `admin_router.py` ✅
- `clear_llm_cache` import replaced with `clear_user_llm_cache` (inline local import in `admin_update_settings`).
- `admin_overview()` response `default_model` key updated: `settings.llm_model` → `settings.upstream_default_model`.
- `_get_current_api_key_status()` updated: `anthropic_api_key`/`openai_api_key` getattr → `upstream_api_key`.
- `admin_get_settings()` response dict: all three `llm_provider`, `llm_model`, `llm_temperature` → `upstream_provider`, `upstream_default_model`, `upstream_temperature`.
- `admin_update_settings()`: all old field mutations replaced, `clear_llm_cache()` → `clear_user_llm_cache(None)`.
- `admin_test_upstream_connection()`: `anthropic_api_key`/`openai_api_key` getattr → `upstream_api_key`.

### 4. `agent/llm.py` ✅
- `clear_llm_cache()` backward-compat alias deleted (last 5 lines of file removed).
- Confirmed by grep: no `clear_llm_cache\b` remaining.

### 5. `agent/graph.py` ✅
- `_compiled_graph = None` dead variable deleted. Grep confirms the only remaining hit is the `get_compiled_graph` function name, not the stale module-level variable.
- Unused `from app.config import settings` import also removed (bonus, correct).
- Stale log message fixed: `model_id or settings.llm_model` → `model_id or '(user-configured)'`.

### 6. `chat_stream_service.py` ✅
- Both `settings.llm_model` refs fixed:
  - Log message: `effective_model_id or '(user-configured)'`
  - Run metadata `model_id`: `effective_model_id or ""`

### 7. No regressions / RAG_package untouched ✅
- RAG_package NOT touched (657 `settings.` refs in RAG_package are pre-existing unrelated code).
- No needed logic accidentally removed.
- `langfuse_service.py` updated defensively with `getattr(settings, "upstream_provider", "")` and `getattr(settings, "upstream_default_model", "")` — guards correctly against missing attributes. This is a bonus fix (not in brief but required since `settings.llm_model` / `settings.llm_provider` would have caused `AttributeError` after T3; the implementer also added it to scope under item 7 of their report).

### 8. Grep Verification ✅
- `grep -rn "settings\.llm_provider|settings\.llm_model|settings\.anthropic_api_key|settings\.openai_api_key|settings\.openai_api_base|settings\.anthropic_api_url" BE/app/ --include="*.py"` → **No matches** (exit 1 = no output).
- `grep -n "clear_llm_cache\b" BE/app/agent/llm.py` → **No matches**.
- `grep -n "_compiled_graph" BE/app/agent/graph.py` → Only `get_compiled_graph` function (line 74) — not the dead variable.
- `grep -n "DEFAULT_UPSTREAM_MODELS" BE/app/services/auth_service.py` → **No matches**.

---

## Implementer Verification Output (from task3-report.md)

```
Settings fields OK
get_upstream_base_url() = http://localhost:8080
clear_llm_cache alias removed OK
_compiled_graph removed OK
No old field references found
```

Tests: `test_langfuse_service.py` — 3 passed.

---

## Observations

1. The implementer made two additional correct fixes beyond the brief:
   - Updated `_emb_openai_base` initialization fallback in `Settings.__init__` (line 66) from `self.openai_api_base` → `self.upstream_url`. This was needed for correctness but not explicitly called out in the brief. ✅ Correct.
   - Updated `langfuse_service.py` to guard against missing `upstream_provider`/`upstream_default_model` attributes. This is required because Task 4's brief explicitly calls for removing the stale `settings.llm_model`/`settings.llm_provider` refs in langfuse — the implementer pre-empted that. ✅ Acceptable (no double-removal risk; uses `getattr` safely).

2. The env var cleanup (`ANTHROPIC_API_KEY` / `OPENAI_API_KEY`) is no longer written when setting/clearing the upstream API key. This is **correct** — those env vars are vendor-specific and should not be conflated with the unified `UPSTREAM_API_KEY`. Existing reads of `ANTHROPIC_API_KEY`/`OPENAI_API_KEY` as fallbacks in `_get_current_api_key_status()` and `admin_test_upstream_connection()` are intentionally preserved for backward-compatible environment variable detection.

No issues found.
