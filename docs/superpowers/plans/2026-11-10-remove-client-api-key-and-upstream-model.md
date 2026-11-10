# Remove ClientAPIKey & Upstream Model Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Completely eliminate the legacy `ClientAPIKey` (`ApiKeyRecord`, `api_keys` table, Personal/Enterprise API key management, `X-API-Key` auth headers) and `Upstream Model` (`UpstreamModelConfig`, `upstream_models` table, Upstream proxy settings `:8080`, upstream sync endpoints/UI) features across Backend and Frontend, leaving only pure Zero-Trust JWT+Cookie authentication and Per-User LangChain LLM Provider architecture.

**Architecture:** 
- In Backend (`BE/`): Drop ORM models `ApiKeyRecord` and `UpstreamModelConfig`, remove associated schemas and CRUD routers, streamline FastAPI auth dependencies (`get_current_user`) to pure JWT Bearer and HttpOnly refresh cookie validation, remove seed API keys from constants, and update integration tests.
- In Frontend (`FE/`): Delete `AdminApiKeysTab.tsx`, `AdminModelsTab.tsx`, and `AdminSettingsTab.tsx`, trim `AdminDashboardModal` to just Users & Overview tabs, remove "Personal API Keys" tab from `SettingsModal`, remove dead API methods, and remove `apiKey` prop plumbing.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL, Pydantic v2, React 19, TypeScript 5.8, Tailwind CSS v4.

**Spec:** Requirement from user: remove both unused features `ClientAPIKey` and `Upstream model` completely from codebase.

## Global Constraints
- Preserve per-user LLM configuration (`user_llm_providers` table, user LLM provider API keys) — do NOT touch per-user LLM keys in Settings.
- Authentication on the web must remain intact via Zero-Trust JWT access token + HttpOnly refresh cookie.
- All backend tests must pass with `uv run pytest`.
- Frontend TypeScript type check and build must succeed with `npm run build`.

---

### Task 1: Backend Database Models & Schemas Cleanup

**Files:**
- Modify: `BE/app/models/auth.py:67-118`
- Modify: `BE/app/models/__init__.py:5-25`
- Modify: `BE/app/schemas/admin.py`
- Modify: `BE/app/schemas/auth.py`
- Modify: `BE/app/schemas/__init__.py`

**Interfaces:**
- Consumes: Nothing
- Produces: Cleaned `BE/app/models/auth.py` without `ApiKeyRecord` and `UpstreamModelConfig`; cleaned schemas without API key requests and upstream proxy requests.

- [ ] **Step 1: Write test verifying ApiKeyRecord and UpstreamModelConfig are removed from app.models**

In `BE/tests/test_legacy_models_removed.py`:
```python
def test_models_no_longer_export_legacy_records():
    import app.models as models
    assert not hasattr(models, "ApiKeyRecord")
    assert not hasattr(models, "UpstreamModelConfig")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd BE && uv run pytest tests/test_legacy_models_removed.py -v`
Expected: FAIL (models still has `ApiKeyRecord`).

- [ ] **Step 3: Remove ApiKeyRecord and UpstreamModelConfig from models**

In `BE/app/models/auth.py`:
Remove `ApiKeyRecord` class and `UpstreamModelConfig` class.
In `BE/app/models/__init__.py`:
Remove `ApiKeyRecord` and `UpstreamModelConfig` from imports and `__all__`.

In `BE/app/schemas/admin.py`:
Remove `CreateApiKeyRequest`, `UpdateApiKeyRequest`, `ApiKeyAdminItem`, `UpstreamModelItem`, `SyncModelsResponse`, `TestConnectionResponse`, `UpdateModelRequest`, `UpdateUpstreamSettingsRequest`.
In `BE/app/schemas/auth.py`:
Remove `CreatePersonalApiKeyRequest`.
In `BE/app/schemas/__init__.py`:
Remove the corresponding exports from imports and `__all__`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd BE && uv run pytest tests/test_legacy_models_removed.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add BE/app/models/ BE/app/schemas/ BE/tests/test_legacy_models_removed.py
git commit -m "refactor(be): remove ApiKeyRecord and UpstreamModelConfig models and schemas"
```

---

### Task 2: Backend Auth Dependencies & Services Cleanup

**Files:**
- Modify: `BE/app/const.py`
- Modify: `BE/app/config.py`
- Modify: `BE/app/auth/dependencies.py`
- Modify: `BE/app/services/auth_service.py`
- Modify: `BE/app/routers/auth_router.py`

**Interfaces:**
- Consumes: Models and schemas from Task 1.
- Produces: Auth dependency `get_current_user` that authenticates solely via Bearer JWT and Cookie; `auth_service.py` without API key hashing/verification or upstream proxy discovery functions; `auth_router.py` without `/api/auth/api-keys` endpoints.

- [ ] **Step 1: Write test verifying auth dependency rejects X-API-Key and requires Bearer/Cookie**

In `BE/tests/test_legacy_auth_removed.py`:
```python
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_x_api_key_no_longer_authenticates():
    res = client.get("/api/auth/me", headers={"X-API-Key": "sk-claude-test-key"})
    assert res.status_code == 401

def test_api_keys_endpoint_removed():
    res = client.get("/api/auth/api-keys")
    assert res.status_code in (404, 405)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd BE && uv run pytest tests/test_legacy_auth_removed.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement minimal code changes**

1. In `BE/app/const.py`:
   - Remove `DEFAULT_SEED_KEYS`, `DEFAULT_ADMIN_KEY`, `DEFAULT_PRO_USER_KEY`, `DEFAULT_FAST_USER_KEY`.
2. In `BE/app/config.py`:
   - Remove `upstream_provider`, `upstream_default_model`, `upstream_temperature`, `upstream_api_key`, `upstream_url`.
3. In `BE/app/auth/dependencies.py`:
   - Remove `x_api_key` and `api_key` arguments from `get_current_user` and `get_optional_user`.
   - Update `extract_bearer_or_api_key` -> `extract_bearer_token(authorization, query_token)`.
4. In `BE/app/services/auth_service.py`:
   - Remove `_MEMORY_KEYS`, `DEFAULT_SEED_KEYS` handling in `ensure_seed_data_sync`.
   - Remove `get_upstream_base_url`, `fetch_live_models_from_proxy`, `sync_upstream_models_to_db`, `list_all_models_sync`.
   - Remove `verify_api_key`, `get_authorized_models_for_key`.
   - Rename/update `verify_token_or_api_key` to `verify_jwt_token`.
5. In `BE/app/routers/auth_router.py`:
   - Remove endpoints:
     - `GET /api/auth/api-keys`
     - `POST /api/auth/api-keys`
     - `DELETE /api/auth/api-keys/{key_id}`
   - In `login` (`POST /api/auth/login`): Remove `req.api_key` handling and `sk-` fallback. Authenticate only with email/username + password.
   - In `_build_auth_profile_dict`: Remove `all_enabled_models` parameter and `api_key` assignments.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd BE && uv run pytest tests/test_legacy_auth_removed.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add BE/app/const.py BE/app/config.py BE/app/auth/dependencies.py BE/app/services/auth_service.py BE/app/routers/auth_router.py BE/tests/test_legacy_auth_removed.py
git commit -m "refactor(auth): remove ClientAPIKey and Upstream proxy auth logic"
```

---

### Task 3: Backend Admin Router & Endpoints Cleanup

**Files:**
- Modify: `BE/app/routers/admin_router.py`

**Interfaces:**
- Consumes: Updated models and services from Task 1 & 2.
- Produces: Cleaned admin router containing only User management, Tool/Skill permissions, User LLM key monitoring, and Overview metrics.

- [ ] **Step 1: Write test verifying admin endpoints for models, api-keys, and upstream settings return 404**

In `BE/tests/test_legacy_admin_endpoints_removed.py`:
```python
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_admin_api_keys_endpoints_removed():
    res = client.get("/api/admin/api-keys")
    assert res.status_code in (404, 405)

def test_admin_models_endpoints_removed():
    res = client.get("/api/admin/models")
    assert res.status_code in (404, 405)

def test_admin_upstream_settings_endpoints_removed():
    res = client.get("/api/admin/settings")
    assert res.status_code in (404, 405)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd BE && uv run pytest tests/test_legacy_admin_endpoints_removed.py -v`
Expected: FAIL.

- [ ] **Step 3: Remove legacy routes from admin_router.py**

In `BE/app/routers/admin_router.py`:
1. In `admin_overview`: remove queries for `ApiKeyRecord` and `UpstreamModelConfig`. Count active users, total users, storage files, tools, and skills instead.
2. Remove `admin_list_models` (`GET /api/admin/models`), `admin_sync_models` (`POST /api/admin/models/sync`), `admin_update_model` (`PATCH /api/admin/models/{model_id}`).
3. Remove `admin_list_api_keys` (`GET /api/admin/api-keys`), `admin_create_api_key` (`POST /api/admin/api-keys`), `admin_update_api_key` (`PATCH /api/admin/api-keys/{key_id}`), `admin_delete_api_key` (`DELETE /api/admin/api-keys/{key_id}`).
4. Remove `admin_get_settings` (`GET /api/admin/settings`), `admin_update_settings` (`PUT /api/admin/settings`), `admin_test_upstream_connection` (`POST /api/admin/settings/test`).
5. Remove unused imports from `app.models` and `app.schemas`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd BE && uv run pytest tests/test_legacy_admin_endpoints_removed.py -v`
Expected: PASS.

- [ ] **Step 5: Update existing BE test suite (tests/test_zero_trust_auth.py, test_claude_features.py)**

Update test files so they log in via `POST /api/auth/login` and use `Authorization: Bearer <token>` instead of `X-API-Key: DEFAULT_ADMIN_KEY`.
Run: `cd BE && uv run pytest`
Expected: ALL backend tests pass.

- [ ] **Step 6: Commit**

```bash
git add BE/app/routers/admin_router.py BE/tests/
git commit -m "refactor(admin): remove legacy api-keys, upstream models, and settings endpoints"
```

---

### Task 4: Frontend API Layer & Types Cleanup

**Files:**
- Modify: `FE/src/types.ts`
- Modify: `FE/src/api/adminApi.ts`
- Modify: `FE/src/api/workspaceApi.ts`
- Modify: `FE/src/api/index.ts`

**Interfaces:**
- Consumes: Cleaned backend APIs.
- Produces: Frontend types and API functions without `ApiKeyAdminItem`, upstream sync/settings, or `apiKey` headers.

- [ ] **Step 1: Check current TypeScript build**

Run: `cd FE && npm run build`
(Baseline check).

- [ ] **Step 2: Update FE/src/types.ts**

- Remove `ApiKeyAdminItem` interface.
- In `AuthSession`, remove `api_key?: string`.
- Update `AdminOverviewStats` to remove `total_keys`, `active_keys`, and `total_upstream_models`.
- In `UpstreamModelItem`, rename or retain as `ModelItem` if referenced by ChatArea/Composer (e.g. `{ id: string; display_name: string; ... }`).

- [ ] **Step 3: Update FE/src/api/adminApi.ts and workspaceApi.ts**

- In `adminApi.ts`:
  - Remove `fetchAdminApiKeys`, `createAdminApiKey`, `updateAdminApiKey`, `deleteAdminApiKey`.
  - Remove `syncAdminModels`, `testAdminUpstreamConnection`, `saveAdminRuntimeSettings`, `updateAdminModel`.
  - Update `fetchAllAdminConsoleData` to fetch only users, overview, tools, and skills.
- In `workspaceApi.ts`:
  - Remove `apiKey` parameter from `fetchWorkspaceCapabilities`. Requests automatically use `authClient` (`Authorization: Bearer <jwt>`).

- [ ] **Step 4: Commit**

```bash
git add FE/src/types.ts FE/src/api/
git commit -m "refactor(fe-api): remove legacy api-key and upstream types and api functions"
```

---

### Task 5: Frontend Admin Console & Settings UI Cleanup

**Files:**
- Delete: `FE/src/components/admin/AdminApiKeysTab.tsx`
- Delete: `FE/src/components/admin/AdminModelsTab.tsx`
- Delete: `FE/src/components/admin/AdminSettingsTab.tsx`
- Modify: `FE/src/components/admin/index.ts`
- Modify: `FE/src/components/admin/AdminOverviewTab.tsx`
- Modify: `FE/src/components/AdminDashboardModal.tsx`
- Modify: `FE/src/components/SettingsModal.tsx`
- Modify: `FE/src/components/Sidebar.tsx`
- Modify: `FE/src/App.tsx`

**Interfaces:**
- Consumes: Cleaned types and API clients from Task 4.
- Produces: Streamlined Admin Console with 2 tabs (`Users` and `Overview`), `SettingsModal` without Personal API Keys, and `Sidebar` without API key switcher.

- [ ] **Step 1: Delete obsolete admin tab components**

Delete:
- `FE/src/components/admin/AdminApiKeysTab.tsx`
- `FE/src/components/admin/AdminModelsTab.tsx`
- `FE/src/components/admin/AdminSettingsTab.tsx`

- [ ] **Step 2: Update FE/src/components/admin/index.ts and AdminOverviewTab.tsx**

- In `FE/src/components/admin/index.ts`: export only `AdminUsersTab` and `AdminOverviewTab`.
- In `FE/src/components/admin/AdminOverviewTab.tsx`: remove cards for "API Keys" and "Upstream Models", display Users, Storage Files, System Tools, and Active Sessions.

- [ ] **Step 3: Streamline AdminDashboardModal.tsx**

- Tab list: only `users` (Users & Permissions) and `overview` (System Overview).
- Remove states: `apiKeys`, `models`, `upstreamUrl`, `provider`, `defaultModel`, `temperature`, `hasApiKey`, `maskedApiKey`.
- Remove handlers for API keys and upstream sync.

- [ ] **Step 4: Streamline SettingsModal.tsx, Sidebar.tsx, and App.tsx**

- In `SettingsModal.tsx`: remove "Personal API Keys" tab completely (users configure LLM provider in "Nhà cung cấp AI", profile in "Hồ sơ", password in "Bảo mật").
- In `Sidebar.tsx`: remove active API key display / switcher in footer if present.
- In `App.tsx`: remove `onSwitchActiveApiKey` and any `apiKey` prop passed down.

- [ ] **Step 5: Verify Frontend build**

Run: `cd FE && npm run build`
Expected: Build succeeds with 0 TypeScript errors.

- [ ] **Step 6: Commit**

```bash
git add FE/
git commit -m "feat(fe-ui): remove ClientAPIKey and Upstream models UI tabs and components"
```

---

### Task 6: Documentation & CLAUDE.md Update

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Update CLAUDE.md**
- Remove references to `ApiKeyRecord`, `api_keys` table, and Personal API Keys.
- Remove references to `UpstreamModelConfig`, `upstream_models` table, and Upstream Proxy `:8080`.
- Update Architecture Summary to reflect pure Zero-Trust JWT+Cookie Auth and Per-User LLM Provider.
- Document that Admin Console contains Users Management & Overview.

- [ ] **Step 2: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md after removing ClientAPIKey and Upstream model"
```
