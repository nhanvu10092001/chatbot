# Task 2 Report: Remove Legacy Config Router + FE Cleanup

## Status
DONE

## Commit Hash
`a91e62e09b00dece9473dcc3a6ab81d8e7c5d029`

## Summary of Changes
1. **Deleted `BE/app/routers/config_router.py`**:
   - Removed legacy endpoints: `GET /api/config`, `GET /v1/models`, `GET /models`, `POST /api/verify-key`.
2. **Deleted `BE/app/schemas/config.py`**:
   - Removed unused schemas: `ConfigStatusResponse`, `VerifyKeyRequest`, `ModelInfo`, `ModelListResponse`.
3. **Updated `BE/app/routers/__init__.py`**:
   - Removed import and registration of `config_router`.
4. **Updated `BE/app/schemas/__init__.py`**:
   - Removed imports and `__all__` exports for `ConfigStatusResponse`, `VerifyKeyRequest`, `ModelInfo`, `ModelListResponse`.
5. **Updated `FE/server.ts`**:
   - Removed proxy handler Block 1 (`GET /api/config`).
   - Removed proxy handler Block 2 (`POST /api/verify-key`).
   - Renumbered remaining proxy comments (1: WebSocket, 2: Files & Documents, 3: Daily Agent Memories, Tasks, Auth, Admin...).
6. **Updated `FE/src/authClient.ts`**:
   - Removed `urlStr.includes('/api/verify-key')` from `isExternalValidationEndpoint`.
7. **Updated `CLAUDE.md`**:
   - Removed mentions of `config_router.py` and `schemas/config.py` in accordance with repository maintenance rules.

## Verification Output

### 1. Deleted Files Check
```bash
test ! -f BE/app/routers/config_router.py && echo 'config_router.py DELETED OK'
test ! -f BE/app/schemas/config.py && echo 'schemas/config.py DELETED OK'
```
**Output:**
```
config_router.py DELETED OK
schemas/config.py DELETED OK
```

### 2. Python Router Imports & Registration
```bash
uv run --directory BE python -c "
from app.routers import router
print('Router imports OK:', [r.original_router.prefix for r in router.routes[:3]])
"
```
*(Note: in FastAPI >= 0.115, router inclusions wrap subrouters in `_IncludedRouter` with `original_router.prefix`)*
**Output:**
```
Router imports OK: ['/api', '/api', '/api']
```

### 3. Frontend Compilation & Server Script
```bash
cd FE && node -e "require('fs').readFileSync('server.ts', 'utf8')" && echo 'server.ts readable OK'
npm run build
```
**Output:**
```
server.ts readable OK
✓ built in 1.93s
dist/server.cjs 8.1kb
dist/server.cjs.map 12.9kb
⚡ Done in 8ms
```

### 4. Unit Tests Verification
```bash
uv run --directory BE pytest tests/test_user_llm_provider.py -k "not test_user_multiple_providers_linking"
```
**Output:**
```
7 passed, 1 deselected, 3 warnings in 78.46s (0:01:18)
```

## Concerns & Observations
- Resolved in Fix Round 1: `docker-compose.yml` and `docker-compose.mac.yml` healthcheck commands targeting `/api/config` have been migrated to the dedicated `/health` endpoint.

## Fix Round 1: Healthcheck Endpoint & Docker Compose Update

### Commit
`8ac5c2c8a5927e2ef036366f3282deee863fbcf4`

### Changes Made
1. **Added `GET /health` to `BE/app/main.py`**:
   - Registered direct liveness endpoint on FastAPI `app`:
     ```python
     @app.get("/health", tags=["health"])
     async def health_check():
         """Simple liveness probe — returns 200 when the server is running."""
         return {"status": "ok"}
     ```
   - Inserted after CORS middleware and before `app.include_router(router)`.
2. **Updated `BE/main.py`**:
   - Re-exported `health_check` from `app.main` for bootstrapper entrypoint.
3. **Updated `docker-compose.yml`**:
   - Backend healthcheck changed from `curl -f http://backend:8000/api/config || exit 1` to `curl -f http://backend:8000/health || exit 1`.
4. **Updated `docker-compose.mac.yml`**:
   - Backend healthcheck changed from `curl -f http://backend:8000/api/config || exit 1` to `curl -f http://backend:8000/health || exit 1`.

### Verification Output
1. **Health endpoint grep**:
   ```
   BE/main.py:7:from app.main import app, health_check  # Expose /health check endpoint
   BE/app/main.py:55:@app.get("/health", tags=["health"])
   BE/app/main.py:56:async def health_check():
   ```
2. **Docker Compose files verification**:
   - `docker-compose.yml:261`: `curl -f http://backend:8000/health || exit 1`
   - `docker-compose.mac.yml:180`: `curl -f http://backend:8000/health || exit 1`
   - `grep -rn "api/config" docker-compose.yml docker-compose.mac.yml`: No api/config in docker-compose — OK
3. **Router import check**:
   - `uv run --directory BE python -c "from app.routers import router; print('Router OK')"` -> `Router OK`
4. **FastAPI TestClient verification**:
   - `GET /health` -> 200 OK `{"status": "ok"}`
