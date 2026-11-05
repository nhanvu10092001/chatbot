# Zero-Trust Multi-Tenant Authentication & Data Isolation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a complete SOTA Zero-Trust Authentication & Multi-Tenant Data Isolation system (Argon2id passwords, 15m JWT Access Tokens in RAM + 14d Rotating `HttpOnly` Refresh Cookies with Reuse Detection, Self-Registration, Admin User Governance, and Per-User scoping across all Files, Memories, Tasks, Projects, Skills, and WebSocket RAG tools).

**Architecture:** We introduce a dedicated `BE/app/auth/` package (`security.py` for Argon2id/JWT/SHA-256 token rotation and `dependencies.py` for FastAPI route/WebSocket guards), expand `BE/app/models.py` with `User`, `AuthSessionRecord`, `ChatThread`, and `user_id` ownership columns (with automatic non-destructive schema migration), enforce mandatory authentication across all routers and WebSocket streams, and upgrade the React Frontend (`LoginScreen.tsx`, `App.tsx`, `AdminDashboardModal.tsx`, `FE/server.ts`) with Sign-In/Sign-Up UI, silent token refresh, and Admin User Management.

**Tech Stack:** FastAPI, SQLAlchemy 2.0, PostgreSQL, `argon2-cffi`, `PyJWT`, React 19, TypeScript 5.8, Tailwind CSS v4, Express 4 Proxy.

**Spec:** `docs/superpowers/specs/2026-11-05-zero-trust-auth-design.md`

## Global Constraints

- All primary keys use RFC 9562 UUIDv7 (`uuid7_str()`).
- Passwords MUST be hashed with Argon2id (`argon2-cffi`); never store plaintext passwords.
- Refresh tokens MUST be hashed with SHA-256 in the database and delivered via `HttpOnly`, `SameSite=Lax` cookies (`claude_refresh_token`).
- Every non-public endpoint and WebSocket turn MUST require a valid authenticated user or API key (no anonymous bypass).
- All user data (`files`, `user_memories`, `daily_tasks`, `projects`, `custom_skills`, `chat_threads`) MUST be isolated by `user_id`.

---

### Task 1: Database Models, Auto-Migration & Cryptographic Auth Engine (`BE/app/models.py`, `BE/app/auth/`)

**Files:**
- Modify: `BE/requirements.txt`
- Modify: `BE/app/models.py`
- Create: `BE/app/auth/__init__.py`
- Create: `BE/app/auth/security.py`
- Create: `BE/app/auth/dependencies.py`
- Test: `BE/tests/test_zero_trust_auth.py`

- [ ] **Step 1: Write failing tests for Argon2id hashing, JWT creation/verification, Refresh Token rotation, and User/Session models**
- [ ] **Step 2: Run pytest to verify failure**
- [ ] **Step 3: Implement `User`, `AuthSessionRecord`, `ChatThread`, and `user_id` columns in `BE/app/models.py`, plus `BE/app/auth/security.py` and `BE/app/auth/dependencies.py`**
- [ ] **Step 4: Run pytest to verify Task 1 tests pass**

---

### Task 2: Auth & Admin Router Upgrade (`BE/app/routers/auth_admin_router.py`)

**Files:**
- Modify: `BE/app/routers/auth_admin_router.py`
- Test: `BE/tests/test_zero_trust_auth.py`

- [ ] **Step 1: Implement `/api/auth/register`, `/api/auth/login` (Argon2id + brute-force lockout + JWT + HttpOnly refresh cookie), `/api/auth/refresh` (rotation + reuse detection), `/api/auth/logout`, `/api/auth/logout-all`, `/api/auth/me`, `/api/auth/sessions`, `/api/auth/change-password`**
- [ ] **Step 2: Implement `/api/admin/users` CRUD (`GET`, `POST`, `PATCH`, `DELETE`) and protect all `/api/admin/*` routes with `Depends(require_admin)`**
- [ ] **Step 3: Remove anonymous bypass in `verify_api_key_and_resolve_models` and secure API key lookup**
- [ ] **Step 4: Run pytest to verify all auth, registration, lockout, refresh rotation, and admin user management tests pass**

---

### Task 3: Multi-Tenant Data Isolation Across Routers, Services & Agent Tools

**Files:**
- Modify: `BE/app/services/document_service.py`
- Modify: `BE/app/routers/document_router.py`
- Modify: `BE/app/services/memory_service.py`
- Modify: `BE/app/routers/memory_router.py`
- Modify: `BE/app/routers/features_router.py`
- Modify: `BE/app/routers/chat_router.py`
- Modify: `BE/app/agent/tools.py`
- Modify: `BE/app/agent/daily_tools.py`
- Modify: `BE/app/agent/graph.py`
- Test: `BE/tests/test_zero_trust_auth.py` & `BE/tests/test_claude_features.py`

- [ ] **Step 1: Add `Depends(get_current_user)` to `document_router.py`, `memory_router.py`, `features_router.py`, and add `/api/chat/threads` endpoints for per-user chat history**
- [ ] **Step 2: Scope `document_service.py`, `memory_service.py`, `features_router.py` by `user_id`**
- [ ] **Step 3: Enforce WebSocket JWT/API-Key authentication in `chat_router.py` and propagate `user_id` into `turn_cfg_dict` so `tools.py` and `daily_tools.py` only access the authenticated user's files, memories, and tasks**
- [ ] **Step 4: Run full backend test suite (`pytest BE/tests/`) and verify 100% pass**

---

### Task 4: Frontend Auth Client, Registration/Login UI, Silent Refresh & Admin Users Console (`FE/`)

**Files:**
- Modify: `FE/server.ts`
- Modify: `FE/src/types.ts`
- Create: `FE/src/authClient.ts`
- Modify: `FE/src/components/LoginScreen.tsx`
- Modify: `FE/src/components/AdminDashboardModal.tsx`
- Modify: `FE/src/components/Sidebar.tsx`
- Modify: `FE/src/App.tsx`

- [ ] **Step 1: Upgrade `FE/server.ts` proxy to forward `Authorization`, `X-API-Key`, `Cookie`, and `Set-Cookie` headers across all routes**
- [ ] **Step 2: Create `FE/src/authClient.ts` managing in-memory Access Token, automatic `/api/auth/refresh` on 401/startup, and authenticated fetch wrapper**
- [ ] **Step 3: Rebuild `FE/src/components/LoginScreen.tsx` with Sign In (Email/Username + Password), Self-Registration (Create Account with password strength meter), and collapsible Personal API Key option (removing public demo keys)**
- [ ] **Step 4: Add **Users Management** tab to `FE/src/components/AdminDashboardModal.tsx` and update `FE/src/App.tsx` + `Sidebar.tsx` to use authenticated requests, per-user chat threads, and secure logout**
- [ ] **Step 5: Build Frontend (`npm run build`) and run end-to-end verification + update `CLAUDE.md`**
