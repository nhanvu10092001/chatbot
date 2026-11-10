# Task 3 Report: Rename Stale Global-LLM Settings to `upstream_*` + Fix Callers

## Status
DONE

## Commit Hash
`7fcb884a2cb18d9e08a90301aa3cff8df1e82e75`

## Summary of Changes

1. **`BE/app/config.py`**:
   - Renamed stale global-LLM settings fields in `Settings.__init__`:
     - `llm_provider` → `upstream_provider`
     - `llm_model` → `upstream_default_model`
     - `llm_temperature` → `upstream_temperature`
     - `llm_max_tokens` → removed (unused)
     - `anthropic_api_key`, `openai_api_key` → `upstream_api_key`
     - `anthropic_api_url`, `openai_api_base` → `upstream_url`
   - In `Settings.__init__` line 71: updated `_emb_openai_base` fallback from `self.openai_api_base` to `self.upstream_url`.
   - In `get_rag_config()`: removed dead `llm_config` construction dictionary and `"llm": llm_config` return key. Cleaned embeddings `openai_api_key` to read directly from `os.getenv("OPENAI_API_KEY") or "test"`.

2. **`BE/app/services/auth_service.py`**:
   - Removed dead import `DEFAULT_UPSTREAM_MODELS` from `app.const`.
   - Updated `get_upstream_base_url()` to read from `settings.upstream_url`.
   - Updated `_fetch_live_models_from_proxy()` API key check from `getattr(settings, "anthropic_api_key", "")` / `getattr(settings, "openai_api_key", "")` to `getattr(settings, "upstream_api_key", "")`.
   - Updated model item `"provider_type"` assignment from `settings.llm_provider` to `settings.upstream_provider`.

3. **`BE/app/routers/admin_router.py`**:
   - Changed import of `clear_llm_cache` to `clear_user_llm_cache`.
   - Updated dashboard summary endpoint (line 100) from `settings.llm_model` to `settings.upstream_default_model`.
   - Updated `_get_current_api_key_status()` from `anthropic_api_key`/`openai_api_key` to `upstream_api_key`.
   - Updated `admin_get_settings()` return dictionary to return `upstream_provider`, `upstream_default_model`, and `upstream_temperature`.
   - Updated `admin_update_settings()` to mutate `upstream_url`, `upstream_provider`, `upstream_default_model`, `upstream_temperature`, `upstream_api_key`, and call `clear_user_llm_cache(None)`.
   - Updated `admin_test_upstream_connection()` to inspect `upstream_api_key`.

4. **`BE/app/agent/llm.py`**:
   - Removed backward compatibility alias `clear_llm_cache()`.

5. **`BE/app/agent/graph.py`**:
   - Removed dead variable `_compiled_graph = None`.
   - Removed unused import `from app.config import settings`.
   - Updated logging statement from `model_id or settings.llm_model` to `model_id or '(user-configured)'`.

6. **`BE/app/services/chat_stream_service.py`**:
   - Updated log message: `model={effective_model_id or '(user-configured)'}`.
   - Updated run metadata: `"model_id": effective_model_id or ""`.

7. **`BE/app/services/langfuse_service.py`**:
   - Updated `default_tags` and `base_metadata` to reference `settings.upstream_provider` and `settings.upstream_default_model`, preventing `AttributeError` during Langfuse trace instrumentation.

---

## Verification Results

### 1. Python Settings & Exports Check
```bash
uv run --directory BE python -c "
from app.config import settings
# Check old fields are gone
assert not hasattr(settings, 'llm_provider'), 'old field llm_provider still present'
assert not hasattr(settings, 'llm_model'), 'old field llm_model still present'
assert not hasattr(settings, 'anthropic_api_key'), 'old field anthropic_api_key still present'
assert not hasattr(settings, 'openai_api_key'), 'old field openai_api_key still present'
# Check new fields exist
assert hasattr(settings, 'upstream_provider'), 'new field upstream_provider missing'
assert hasattr(settings, 'upstream_url'), 'new field upstream_url missing'
assert hasattr(settings, 'upstream_api_key'), 'new field upstream_api_key missing'
print('Settings fields OK')

from app.services.auth_service import get_upstream_base_url
url = get_upstream_base_url()
print('get_upstream_base_url() =', url)

from app.agent.llm import get_llm_for_model, clear_user_llm_cache
# Verify clear_llm_cache is gone
try:
    from app.agent.llm import clear_llm_cache
    print('ERROR: clear_llm_cache should be deleted')
except ImportError:
    print('clear_llm_cache alias removed OK')

from app.agent.graph import _dynamic_graphs
try:
    from app.agent.graph import _compiled_graph
    print('ERROR: _compiled_graph should be deleted')
except ImportError:
    print('_compiled_graph removed OK')
"
```
**Output:**
```
Settings fields OK
get_upstream_base_url() = http://localhost:8080
clear_llm_cache alias removed OK
_compiled_graph removed OK
```

### 2. Search for Remaining Old Field References
```bash
grep -rn "settings\.llm_provider\|settings\.llm_model\|settings\.anthropic_api_key\|settings\.openai_api_key\|settings\.openai_api_base\|settings\.anthropic_api_url" BE/app/ --include="*.py" | grep -v "__pycache__" || echo "No old field references found"
```
**Output:**
```
No old field references found
```

### 3. Unit Tests
- `BE/tests/test_langfuse_service.py`: 3 passed in 0.03s.

---

## Concerns & Observations
None. All old global LLM configuration attributes have been renamed to `upstream_*` or eliminated, callers updated, and backward-compatibility aliases/dead variables cleanly removed.
