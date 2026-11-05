# Zero-Trust Multi-Tenant Authentication & Data Isolation Design Spec

**Date:** 2026-11-05  
**Status:** Approved  
**Scope:** Backend (`BE/`), Frontend (`FE/`), Database Schema & Migrations

---

## 1. Objectives & Security Goals

1. **Mandatory Authentication (Zero Anonymous Access)**: Every user MUST authenticate before accessing any application feature, REST API endpoint, or WebSocket chat stream. Anonymous fallback in `verify_api_key_and_resolve_models` is removed.
2. **SOTA Password & Token Security**:
   - **Argon2id** (`argon2-cffi`) password hashing with automatic parameter verification and rehash check.
   - **Dual-Token Architecture**:
     - Short-lived **JWT Access Token** (`HS256`, 15-minute TTL) stored in Frontend memory (RAM) and sent via `Authorization: Bearer <token>`.
     - Rotating **Opaque Refresh Token** (384-bit entropy, 14-day TTL, hashed with `SHA-256` in PostgreSQL) stored in an `HttpOnly`, `SameSite=Lax` cookie (`claude_refresh_token`), complete with **Token Family Reuse Detection**.
   - **Account Brute-Force Protection**: Lock account for 15 minutes after 5 consecutive failed password attempts (`failed_login_attempts`, `locked_until`).
3. **Self-Registration & Admin User Governance**:
   - Users can self-register (`POST /api/auth/register`) with Full Name, Username, Email, and Password.
   - Pre-seeded default Administrator account (`admin` / `admin@claude.local`) hashed with Argon2id on startup.
   - Enterprise Admin Console includes a **Users Management** tab to inspect, create, lock/unlock, promote/demote, reset passwords, and configure per-user `allowed_models` entitlements.
4. **Full Per-User Multi-Tenant Isolation**:
   - All user-generated resources (`StorageFile`, `UserMemory`, `DailyTask`, `ProjectWorkspace`, `CustomSkill`, `ChatThread`, `ApiKeyRecord`) carry a `user_id` column and are strictly scoped to the authenticated user.
   - LangGraph RAG & Daily Agent tools (`tools.py`, `daily_tools.py`, `graph.py`) receive `user_id` in `RunnableConfig["configurable"]["user_id"]` and enforce ownership checks.

---

## 2. Database Schema (`BE/app/models.py`)

### 2.1 `User` (`__tablename__ = "users"`)
- `id`: `String(36)` PK (UUIDv7)
- `email`: `String(255)`, unique, indexed, not null (stored lowercase)
- `username`: `String(100)`, unique, indexed, not null (stored lowercase)
- `full_name`: `String(200)`, nullable
- `password_hash`: `String(255)`, not null (Argon2id hash)
- `role`: `String(30)`, default `"user"`, indexed (`"admin"` | `"user"`)
- `allowed_models`: `JSONB`, default `["*"]`
- `default_model`: `String(200)`, default `"claude-sonnet-4-6"`
- `allowed_tools`: `JSONB`, default `["*"]`
- `is_active`: `Boolean`, default `True`, indexed
- `failed_login_attempts`: `Integer`, default `0`
- `locked_until`: `DateTime`, nullable
- `last_login_at`: `DateTime`, nullable
- `created_at`: `DateTime`, default UTC now
- `updated_at`: `DateTime`, default UTC now

### 2.2 `AuthSessionRecord` (`__tablename__ = "auth_sessions"`)
- `id`: `String(36)` PK (UUIDv7)
- `user_id`: `String(36)`, indexed, not null
- `token_family_id`: `String(36)`, indexed, not null
- `refresh_token_hash`: `String(128)`, unique, indexed, not null (SHA-256 hex digest)
- `user_agent`: `String(500)`, nullable
- `ip_address`: `String(64)`, nullable
- `is_revoked`: `Boolean`, default `False`, indexed
- `expires_at`: `DateTime`, not null
- `created_at`: `DateTime`, default UTC now
- `rotated_at`: `DateTime`, nullable

### 2.3 `ChatThread` (`__tablename__ = "chat_threads"`)
- `id`: `String(36)` PK (UUIDv7)
- `user_id`: `String(36)`, indexed, not null
- `title`: `String(300)`, default `"New Chat"`
- `project_id`: `String(36)`, nullable, indexed
- `is_starred`: `Boolean`, default `False`
- `messages`: `JSONB`, default `list`
- `created_at`: `DateTime`, default UTC now
- `updated_at`: `DateTime`, default UTC now

### 2.4 Tenant Ownership Columns on Existing Tables
Add `user_id = Column(String(36), nullable=True, index=True)` (with automatic schema upgrade via SQLAlchemy `ALTER TABLE ... ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)` on startup so existing PostgreSQL databases upgrade seamlessly without data loss) to:
- `StorageFile` (`files`)
- `UserMemory` (`user_memories`)
- `DailyTask` (`daily_tasks`)
- `ProjectWorkspace` (`projects`)
- `CustomSkill` (`custom_skills`)
- `ApiKeyRecord` (`api_keys`) + `key_hash = Column(String(128), nullable=True, index=True)`

---

## 3. Authentication & Security Engine (`BE/app/auth/`)

- **`BE/app/auth/security.py`**:
  - `hash_password(password: str) -> str` and `verify_password(plain: str, hashed: str) -> tuple[bool, bool]` using `argon2.PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)`.
  - `validate_password_strength(password: str) -> Optional[str]`: Minimum 8 characters, at least 1 letter and 1 digit.
  - `create_access_token(user_dict: dict, session_id: Optional[str] = None, ttl_seconds: int = 900) -> tuple[str, int]`: Signs JWT (`HS256`) with `sub`, `username`, `email`, `role`, `sid`, `iat`, `exp`, `iss="claude-workspace"`.
  - `decode_access_token(token: str) -> dict`: Validates JWT signature, expiration, and issuer.
  - `generate_refresh_token() -> tuple[str, str]`: Generates 48-byte URL-safe token and its `SHA-256` hex digest.
  - `hash_token_sha256(raw: str) -> str`: Deterministic SHA-256 hash for refresh tokens and API keys.
- **`BE/app/auth/dependencies.py`**:
  - `get_current_user`: FastAPI dependency extracting bearer JWT from `Authorization` header, `X-API-Key` header, or `access_token` query/cookie for binary `<img>` endpoints. Raises `401 Unauthorized` if missing, invalid, expired, or disabled.
  - `require_admin`: FastAPI dependency wrapping `get_current_user` and enforcing `role == "admin"` (`403 Forbidden` otherwise).

---

## 4. API Endpoints & WebSocket Enforcement

- **Public Auth Routes (`/api/auth/*`)**:
  - `POST /api/auth/register`: Creates new user account, establishes `AuthSessionRecord`, sets `HttpOnly` refresh cookie (`claude_refresh_token`), and returns `access_token` + user profile + authorized models.
  - `POST /api/auth/login`: Authenticates via `identifier` (email or username) + `password` OR `api_key`. Enforces brute-force lockout, sets `HttpOnly` refresh cookie, and returns `access_token` + user profile.
  - `POST /api/auth/refresh`: Reads `claude_refresh_token` from cookie (or request body fallback), detects reuse of already-rotated tokens (revoking the entire `token_family_id` on reuse), issues a rotated refresh cookie and new 15-minute `access_token`.
  - `POST /api/auth/logout` & `POST /api/auth/logout-all`: Revokes active session(s) and clears the refresh cookie.
- **Authenticated User Routes**:
  - `GET /api/auth/me`: Returns current user profile, role, and authorized models.
  - `POST /api/auth/change-password`: Verifies current password, updates Argon2id hash, and revokes other sessions.
  - `GET /api/auth/sessions` & `DELETE /api/auth/sessions/{session_id}`: Lists and revokes active login sessions.
  - `GET /api/chat/threads`, `PUT /api/chat/threads/{thread_id}`, `DELETE /api/chat/threads/{thread_id}`: Per-user conversation history persistence.
- **Admin User Management Routes (`/api/admin/users*`)**:
  - `GET /api/admin/users`: Lists all registered users with status, role, model entitlements, and login timestamps.
  - `POST /api/admin/users`: Admin-provisioned user creation.
  - `PATCH /api/admin/users/{user_id}`: Update role, `allowed_models`, `default_model`, `is_active`, Unlock brute-force lockout, or reset password.
  - `DELETE /api/admin/users/{user_id}`: Delete user and revoke all their sessions.
- **WebSocket (`/ws/chat`)**:
  - Verifies JWT token (`?token=...` query parameter, `Authorization` header, or message payload `access_token`/`api_key`) before processing any chat turn. Closes or rejects with error if unauthenticated.
  - Injects authenticated `user_id` into `turn_cfg_dict["user_id"]` and filters `selected_file_ids` against user-owned files.
