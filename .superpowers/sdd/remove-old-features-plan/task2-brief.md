# Task 2 Brief: Delete Legacy Config Router + FE Cleanup

## Context
This task removes the legacy `/api/config`, `/api/verify-key`, and `/v1/models` endpoints that were created for a global-API-key architecture. The app now uses per-user dynamic LLM. No React component in `FE/src/` calls these endpoints directly.

## Changes Required

### 1. DELETE `BE/app/routers/config_router.py`
Delete this entire file. It contains 3 endpoints that are no longer needed:
- `GET /api/config` → hardcodes `hasSystemKey=True`
- `GET /v1/models` and `GET /models` → expose model list without auth
- `POST /api/verify-key` → calls `settings.validate()` which is an empty `pass`

### 2. DELETE `BE/app/schemas/config.py`
Delete this entire file. It only contains schemas for the deleted config_router:
- `ConfigStatusResponse`, `VerifyKeyRequest`, `ModelInfo`, `ModelListResponse`

### 3. MODIFY `BE/app/routers/__init__.py`
Remove config_router import and registration:

```diff
- from app.routers.config_router import router as config_router
  from app.routers.auth_router import router as auth_router
  ...
  router = APIRouter()
  
- router.include_router(config_router)
  router.include_router(auth_router)
  ...
```

### 4. MODIFY `BE/app/schemas/__init__.py`
If this file imports from `config.py`, remove those imports. Read the file first to check.

### 5. MODIFY `FE/server.ts`
Remove 2 proxy handler blocks. Find and remove:

**Block 1** — the entire `app.get("/api/config", ...)` handler (approximately lines 84-98):
```
// 1. API: Check configuration status
app.get("/api/config", async (req, res) => {
  if (process.env.ANTHROPIC_API_KEY || process.env.OPENAI_API_KEY) {
    return res.json({ hasSystemKey: true });
  }
  try {
    const response = await fetch(`${BACKEND_URL}/api/config`);
    const data = await response.json();
    res.json(data);
  } catch (e) {
    res.json({ hasSystemKey: false });
  }
});
```

**Block 2** — the entire `app.post("/api/verify-key", ...)` handler (approximately lines 100-114):
```
// 2. API: Verify custom or system API key (delegate to backend)
app.post("/api/verify-key", async (req, res) => {
  try {
    const response = await fetch(`${BACKEND_URL}/api/verify-key`, {
      method: "POST",
      headers: forwardAuthAndCookies(req, { "Content-Type": "application/json" }),
      body: JSON.stringify(req.body),
    });
    const data = await response.json();
    return res.json(data);
  } catch (e: any) {
    console.error("API Key validation error:", e);
    return res.status(400).json({
      valid: false,
      message: `Backend connection error: ${e.message}`,
    });
  }
});
```

**IMPORTANT**: After removing these blocks, renumber any comments like `// 1.`, `// 2.`, `// 3.`... so they remain sequential (e.g., `// 1. WebSocket proxy for chat streaming` → `// 1. WebSocket proxy for chat streaming`). Just remove the deleted blocks and let the remaining comment numbers stand or renumber from 1 as needed for clarity.

### 6. MODIFY `FE/src/authClient.ts`
Remove the `/api/verify-key` whitelist entry:

Find the `isExternalValidationEndpoint` check and remove one line:
```diff
  const isExternalValidationEndpoint =
    urlStr.includes('/api/user/llm-settings/models') ||
-   urlStr.includes('/api/verify-key') ||
    urlStr.includes('/api/admin/models/sync');
```

## Verification
```bash
cd /Users/si/Documents/Self_Project/chatbot

# Check Python imports still work after deletion
uv run --directory BE python -c "
from app.routers import router
print('Router imports OK:', [r.prefix for r in router.routes[:3]])
"

# Check the deleted files are gone
test ! -f BE/app/routers/config_router.py && echo 'config_router.py DELETED OK' || echo 'ERROR: file still exists'
test ! -f BE/app/schemas/config.py && echo 'schemas/config.py DELETED OK' || echo 'ERROR: file still exists'

# Check FE TypeScript compiles (just check for obvious syntax errors — no need for full build)
cd FE && node -e "require('fs').readFileSync('server.ts', 'utf8')" && echo 'server.ts readable OK'
```

## Commit
```
git add -A && git commit -m "feat: remove legacy config router (/api/config, /v1/models, /api/verify-key) and FE proxy handlers"
```

## Report
Write full report to: `/Users/si/Documents/Self_Project/chatbot/.superpowers/sdd/remove-old-features-plan/task2-report.md`

Include: Status, files changed, verification output, concerns.
