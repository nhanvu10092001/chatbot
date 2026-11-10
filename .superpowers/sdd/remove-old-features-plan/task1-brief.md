# Task 1 Brief: Fix Latent Bug — `ServiceBundle.llm = None`

## Context
This is a cleanup/refactor task on a FastAPI + LangGraph chatbot project. The project uses a **per-user dynamic LLM** architecture — there is NO global system LLM. The `ServiceBundle` in `registry.py` has a `self.llm` field that is always initialized as `None` (the global LLM was removed when per-user architecture was adopted). This causes a **latent crash** when `inspect_image` / `inspect_image_async` are called in MCP local fallback mode.

## Requirement

### File 1: `BE/app/services/registry.py`

Remove the `llm` parameter and field from `ServiceBundle`:

1. In `ServiceBundle.__init__`, remove `llm: object` from the signature and remove `self.llm = llm`
2. In `_initialize_services()`, remove `llm=None` from the `ServiceBundle(...)` constructor call
3. Keep all other fields (`embeddings`, `rag_config`, `_rag_plugin`, `_indexing_service`, `_query_service`, `_deletion_service`, `_reranker`) exactly as they are

### File 2: `BE/app/agent/tools/image_tools.py`

Fix `inspect_image` (sync) and `inspect_image_async` to use `get_llm_for_model` instead of `services.llm`.

**Current code (sync, around line 365-390):**
```python
def inspect_image(...):
    ...
    services = get_services()
    ...
    resp = services.llm.invoke([msg])
```

**New code (sync):**
```python
def inspect_image(..., config: Optional[RunnableConfig] = None):
    ...
    from app.agent.llm import get_llm_for_model
    from app.agent.tools.scope import get_turn_user_id
    uid = get_turn_user_id(config)
    llm = get_llm_for_model(user_id=uid)
    resp = llm.invoke([msg])
```

**Current code (async, around line 420-445):**
```python
async def inspect_image_async(...):
    ...
    services = get_services()
    ...
    resp = await services.llm.ainvoke([msg], config=config)
```

**New code (async):**
```python
async def inspect_image_async(..., config: Optional[RunnableConfig] = None):
    ...
    from app.agent.llm import get_llm_for_model
    from app.agent.tools.scope import get_turn_user_id
    uid = get_turn_user_id(config)
    llm = get_llm_for_model(user_id=uid)
    resp = await llm.ainvoke([msg], config=config)
```

**Important**: 
- If `services = get_services()` is imported/used **only** for `services.llm` in the inspect functions, remove that call entirely. If `get_services()` is used for other purposes in the same function (e.g., embeddings), keep it.
- Check carefully whether `get_services` import can be removed from the file entirely after this change, or if it's used elsewhere in `image_tools.py`.
- Do NOT change function signatures visible to callers (StructuredTool definitions in catalog.py). The `config: Optional[RunnableConfig]` parameter should already exist via the LangChain tool injection mechanism.

## Verification
After making changes, run:
```bash
cd /Users/si/Documents/Self_Project/chatbot/BE
uv run python -c "
from app.services.registry import get_services, ServiceBundle
svc = get_services()
assert not hasattr(svc, 'llm'), 'llm field must be removed'
print('registry OK — llm field removed')

from app.agent.tools.image_tools import inspect_image, inspect_image_async
print('image_tools imports OK')
"
```

## Commit
Commit with message: `fix: remove ServiceBundle.llm=None latent bug, fix inspect_image to use per-user LLM`

## Report
Write your full report to: `/Users/si/Documents/Self_Project/chatbot/.superpowers/sdd/remove-old-features-plan/task1-report.md`

Report must include:
- Status: DONE / DONE_WITH_CONCERNS / BLOCKED
- Files changed
- Exact verification command run and its output
- Any concerns or edge cases noted
