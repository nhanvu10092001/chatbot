# Task 4 Brief: Remove Dead Aliases + Fix Langfuse Tags

## Context
This task is a batch of small, independent cleanups across 3 files. Each change is mechanical.

## Changes Required

### 1. MODIFY `BE/app/services/chat_stream_service.py`

**A. Remove `_ThinkingTagSplitter` alias** (line ~320):
```diff
- _ThinkingTagSplitter = ThinkingTagSplitter
```

**B. Remove `_stream_to_ws` alias** (line ~886, near end of file):
```diff
- _stream_to_ws = stream_chat_to_ws
```

### 2. MODIFY `BE/app/routers/chat_router.py`

Update imports and `__all__` to remove the underscore-prefixed aliases:

```diff
  from app.services.chat_stream_service import (
-     _ThinkingTagSplitter,
+     ThinkingTagSplitter,
      stream_chat_to_ws,
-     _stream_to_ws,
  )
```

Also find `__all__` and update:
```diff
  __all__ = [
      "stream_chat_to_ws",
-     "_stream_to_ws",
-     "_ThinkingTagSplitter",
+     "ThinkingTagSplitter",
  ]
```

**IMPORTANT**: After removing `_ThinkingTagSplitter` and `_stream_to_ws` from `chat_router.py`, search the entire file for any internal usages of `_ThinkingTagSplitter` or `_stream_to_ws` and replace them with `ThinkingTagSplitter` and `stream_chat_to_ws` respectively.

### 3. MODIFY `BE/app/services/langfuse_service.py`

**A. Remove `"graph-rag"` stale tag and the empty `settings.llm_provider` from default tags:**
```diff
- default_tags = ["graph-rag", "agentic-retrieval", settings.llm_provider]
+ default_tags = ["agentic-retrieval"]
```

**B. Remove stale metadata fields that reference always-empty settings:**
```diff
  base_metadata: Dict[str, Any] = {
-     "llm_model": settings.llm_model,
-     "llm_provider": settings.llm_provider,
      "embeddings_model": settings.embeddings_model,
      "recursion_limit": settings.recursion_limit,
  }
```

**IMPORTANT**: After Task 3, `settings.llm_model` and `settings.llm_provider` no longer exist. This task removes those references from `langfuse_service.py`. If there are any `from app.config import settings` imports in `langfuse_service.py`, they should remain (since `settings.embeddings_model` and `settings.recursion_limit` are still valid).

## Verification
```bash
cd /Users/si/Documents/Self_Project/chatbot

uv run --directory BE python -c "
# Test chat_router imports work with renamed exports
from app.routers.chat_router import ThinkingTagSplitter, stream_chat_to_ws
print('chat_router exports OK:', ThinkingTagSplitter.__name__, stream_chat_to_ws.__name__)

# Test _stream_to_ws and _ThinkingTagSplitter are gone
try:
    from app.routers.chat_router import _stream_to_ws
    print('ERROR: _stream_to_ws should be removed')
except ImportError:
    print('_stream_to_ws removed OK')

try:
    from app.services.chat_stream_service import _ThinkingTagSplitter
    print('ERROR: _ThinkingTagSplitter should be removed')  
except ImportError:
    print('_ThinkingTagSplitter removed OK')

# Test langfuse service imports OK
from app.services.langfuse_service import get_langfuse_callback_handler, is_langfuse_enabled
print('langfuse_service OK')
"

# Check no remaining references to old aliases
grep -n "_ThinkingTagSplitter\|_stream_to_ws" BE/app/routers/chat_router.py BE/app/services/chat_stream_service.py || echo "No old alias references found"

# Check no remaining stale langfuse metadata
grep -n '"graph-rag"\|settings\.llm_model\|settings\.llm_provider' BE/app/services/langfuse_service.py || echo "No stale langfuse refs found"
```

## Commit
```
git add -A && git commit -m "chore: remove dead aliases (_stream_to_ws, _ThinkingTagSplitter) and fix stale Langfuse tags"
```

## Report
Write full report to: `/Users/si/Documents/Self_Project/chatbot/.superpowers/sdd/remove-old-features-plan/task4-report.md`
