# Task 3 Brief: Rename Stale Global-LLM Settings to `upstream_*` + Fix Callers

## Context
`Settings` class in `config.py` has fields `llm_provider`, `llm_model`, `llm_temperature`, `anthropic_api_key`, `anthropic_api_url`, `openai_api_key`, `openai_api_base` — all initialized to `""`. These were left over from the old global-LLM architecture. They now only serve the **upstream proxy** (for model catalog discovery), NOT the per-user chat LLM. We rename them to `upstream_*` to clarify their actual role, and clean up all callers.

Also in this task:
- Remove `clear_llm_cache()` backward-compat alias from `agent/llm.py`
- Remove `_compiled_graph = None` dead variable from `agent/graph.py`
- Remove `DEFAULT_UPSTREAM_MODELS` dead import from `auth_service.py`

## Changes Required

### 1. MODIFY `BE/app/config.py`

**A. Rename the stale LLM fields in `Settings.__init__`:**
```diff
-        # LLM Config: Global default LLM removed. All models are dynamically resolved per-user.
-        self.llm_provider = ""
-        self.llm_model = ""
-        self.llm_temperature = 0.7
-        self.llm_max_tokens = 4096
-        self.anthropic_api_key = ""
-        self.anthropic_api_url = ""
-        self.openai_api_key = ""
-        self.openai_api_base = ""
+        # Upstream Proxy Config — used ONLY for model catalog discovery (admin model sync).
+        # NOT the per-user chat LLM. All chat LLMs are configured per-user via llm_provider_service.
+        self.upstream_provider = ""         # proxy type hint: "claude" | "openai"
+        self.upstream_default_model = ""    # reference model for admin display only
+        self.upstream_temperature = 0.7     # admin-managed default temperature
+        self.upstream_api_key = ""          # API key for upstream proxy
+        self.upstream_url = ""              # e.g. http://host.docker.internal:8080
```

**B. In `get_rag_config()`, remove the dead `llm_config` block and the `"llm"` key:**

The current `get_rag_config()` builds an `llm_config` dict from these empty fields and passes it as `"llm"` key. Remove it entirely:

```diff
  def get_rag_config(self) -> Dict[str, Any]:
-     openai_key = os.getenv("OPENAI_API_KEY") or self.openai_api_key
-
-     llm_config: Dict[str, Any] = {
-         "provider": self.llm_provider,
-         "model": self.llm_model,
-         "temperature": self.llm_temperature,
-     }
-     if self.llm_provider == "claude":
-         llm_config["anthropic_api_key"] = self.anthropic_api_key or None
-         llm_config["anthropic_api_url"] = self.anthropic_api_url or None
-         llm_config["max_tokens"] = self.llm_max_tokens
-     else:
-         llm_config["openai_api_key"] = self.openai_api_key or None
-         llm_config["openai_api_base"] = self.openai_api_base or None
-         llm_config["openai"] = {
-             "model": self.llm_model,
-             "temperature": self.llm_temperature,
-             "openai_api_key": self.openai_api_key or None,
-             "openai_api_base": self.openai_api_base or None,
-         }

      # Extraction / OCR config overrides
      extraction_cfg = copy.deepcopy(self.raw.get("extraction", {}))
      ...
      return {
          "vector_store": { ... },
-         "llm": llm_config,
          "embeddings": { ... },
          ...
      }
```

**IMPORTANT**: Read the full `get_rag_config()` method carefully. Only remove the `llm_config` construction block and the `"llm": llm_config` line from the return dict. Leave all other keys (`vector_store`, `embeddings`, `retriever`, `query_transform`, `adaptive`, `reranking`, `extraction`, `subagents`, `chunking`, `agent`) intact.

Also remove the now-unused `openai_key` variable line (`openai_key = os.getenv("OPENAI_API_KEY") or self.openai_api_key`) if it was only used in the llm_config block.

### 2. MODIFY `BE/app/services/auth_service.py`

**A. Remove dead import:**
```diff
  from app.const import (
-     DEFAULT_UPSTREAM_MODELS,
      DEFAULT_SEED_KEYS,
      DEFAULT_SEED_USERS,
  )
```

**B. Update `get_upstream_base_url()` to use renamed field:**
```diff
  def get_upstream_base_url() -> str:
      raw = (
          os.getenv("UPSTREAM_PROXY_URL")
-         or settings.anthropic_api_url
-         or settings.openai_api_base
+         or settings.upstream_url
          or "http://localhost:8080"
      )
```

### 3. MODIFY `BE/app/routers/admin_router.py`

**A. Update import of `clear_llm_cache` → `clear_user_llm_cache`:**
Find the import of `clear_llm_cache` from `app.agent.llm` and change it to `clear_user_llm_cache`.

**B. Update `admin_get_settings()` return dict** (around lines 900-915):
```diff
      return {
          "upstream_url": get_upstream_base_url(),
-         "provider": settings.llm_provider,
-         "default_model": settings.llm_model,
-         "temperature": settings.llm_temperature,
+         "provider": settings.upstream_provider,
+         "default_model": settings.upstream_default_model,
+         "temperature": settings.upstream_temperature,
          "recursion_limit": settings.recursion_limit,
          "has_api_key": has_key,
          "api_key_masked": masked_key,
      }
```

**C. Update `admin_update_settings()` body** (around lines 915-962):
Replace all references to old settings fields:
```diff
-     settings.anthropic_api_url = clean_url
-     settings.openai_api_base = (
-         f"{clean_url.rstrip('/')}/v1" if not clean_url.endswith("/v1") else clean_url
-     )
+     settings.upstream_url = clean_url
      os.environ["UPSTREAM_PROXY_URL"] = clean_url

      if req.provider is not None and req.provider.strip():
          p = req.provider.strip().lower()
          if p in ("claude", "openai"):
-             settings.llm_provider = p
+             settings.upstream_provider = p
              os.environ["LLM_PROVIDER"] = p

      if req.default_model is not None and req.default_model.strip():
-         settings.llm_model = req.default_model.strip()
+         settings.upstream_default_model = req.default_model.strip()
          os.environ["LLM_MODEL"] = req.default_model.strip()

      if req.temperature is not None:
-         settings.llm_temperature = float(req.temperature)
+         settings.upstream_temperature = float(req.temperature)
          os.environ["LLM_TEMPERATURE"] = str(req.temperature)

      if req.clear_api_key:
-         settings.anthropic_api_key = ""
-         settings.openai_api_key = ""
+         settings.upstream_api_key = ""
          os.environ["UPSTREAM_API_KEY"] = ""
-         os.environ["ANTHROPIC_API_KEY"] = ""
-         os.environ["OPENAI_API_KEY"] = ""
      elif req.api_key is not None and req.api_key.strip():
          clean_key = req.api_key.strip()
-         settings.anthropic_api_key = clean_key
-         settings.openai_api_key = clean_key
+         settings.upstream_api_key = clean_key
          os.environ["UPSTREAM_API_KEY"] = clean_key
-         os.environ["ANTHROPIC_API_KEY"] = clean_key
-         os.environ["OPENAI_API_KEY"] = clean_key

-     clear_llm_cache()
+     clear_user_llm_cache(None)
```

**D. Also update `admin_get_settings()` line ~100** that references `settings.llm_model`:
```diff
-         "default_model": settings.llm_model,
+         "default_model": settings.upstream_default_model,
```

**E. Also update `admin_get_settings()` line ~906-908**:
```diff
-         "provider": settings.llm_provider,
-         "default_model": settings.llm_model,
-         "temperature": settings.llm_temperature,
+         "provider": settings.upstream_provider,
+         "default_model": settings.upstream_default_model,
+         "temperature": settings.upstream_temperature,
```

**IMPORTANT**: Read the full `admin_router.py` file and update ALL occurrences of the old field names. Run a search for `settings.llm_`, `settings.anthropic_`, `settings.openai_api_key`, `settings.openai_api_base` before committing.

### 4. MODIFY `BE/app/agent/llm.py`

Remove the `clear_llm_cache()` backward-compat alias at the end of the file:
```diff
- def clear_llm_cache() -> None:
-     """Backward compatibility alias."""
-     clear_user_llm_cache(None)
```

### 5. MODIFY `BE/app/agent/graph.py`

**A. Remove dead variable:**
```diff
  _compiled_graph = None    # DELETE THIS LINE
  _dynamic_graphs: Dict[tuple, Any] = {}
  _lock = threading.Lock()
```

**B. Fix stale log message** (search for `settings.llm_model` in graph.py):
```diff
-     f"Creating LangGraph Daily Agent with LLM model: {model_id or settings.llm_model} "
+     f"Creating LangGraph Daily Agent with LLM model: {model_id or '(user-configured)'} "
```

### 6. MODIFY `BE/app/services/chat_stream_service.py`

Fix 2 occurrences of `settings.llm_model`:
```diff
- f"(model={effective_model_id or settings.llm_model}, ..."
+ f"(model={effective_model_id or '(user-configured)'}, ..."

- "model_id": effective_model_id or settings.llm_model,
+ "model_id": effective_model_id or "",
```

## Verification
```bash
cd /Users/si/Documents/Self_Project/chatbot

# Full Python import check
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

# Search for any remaining old field references
grep -rn "settings\.llm_provider\|settings\.llm_model\|settings\.anthropic_api_key\|settings\.openai_api_key\|settings\.openai_api_base\|settings\.anthropic_api_url" BE/app/ --include="*.py" | grep -v "__pycache__" || echo "No old field references found"
```

## Commit
```
git add -A && git commit -m "refactor: rename stale global-LLM settings to upstream_*, remove dead aliases and variables"
```

## Report
Write full report to: `/Users/si/Documents/Self_Project/chatbot/.superpowers/sdd/remove-old-features-plan/task3-report.md`
