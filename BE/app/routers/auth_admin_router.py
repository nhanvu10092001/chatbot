"""FastAPI router for Zero-Trust Authentication (Argon2id + JWT + Rotating HttpOnly Refresh Cookie), RBAC, and Enterprise Admin Console."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import os
import re
import secrets
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Request, Response
import httpx
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user, require_admin
from app.auth.security import (
    ACCESS_TOKEN_TTL_SECONDS,
    ACCOUNT_LOCKOUT_MINUTES,
    MAX_FAILED_LOGIN_ATTEMPTS,
    REFRESH_COOKIE_NAME,
    REFRESH_TOKEN_TTL_DAYS,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token_sha256,
    validate_password_strength,
    verify_password,
)
from app.config import normalize_host_url, settings
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.auth_admin_router")

router = APIRouter(prefix="/api", tags=["auth_admin"])

# Default fallback models matching localhost:8080/v1/models
DEFAULT_UPSTREAM_MODELS: List[Dict[str, Any]] = [
    {
        "id": "claude-sonnet-4-6",
        "display_name": "Claude Sonnet 4.6 (Thinking)",
        "owned_by": "anthropic",
        "description": "Smart, balanced model for everyday multimodal, coding & RAG tasks",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 1,
    },
    {
        "id": "claude-opus-4-6-thinking",
        "display_name": "Claude Opus 4.6 (Thinking)",
        "owned_by": "anthropic",
        "description": "Deepest reasoning & complex multi-document synthesis",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 2,
    },
    {
        "id": "claude-opus-4-6",
        "display_name": "Claude Opus 4.6",
        "owned_by": "antigravity",
        "description": "Flagship Claude Opus 4.6 model",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 3,
    },
    {
        "id": "claude-opus-4-7",
        "display_name": "Claude Opus 4.7",
        "owned_by": "antigravity",
        "description": "claude-opus-4-7 -> claude-opus-4-6-thinking",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 4,
    },
    {
        "id": "claude-opus-4-8",
        "display_name": "Claude Opus 4.8",
        "owned_by": "antigravity",
        "description": "claude-opus-4-8 -> claude-opus-4-6-thinking",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 5,
    },
    {
        "id": "claude-haiku-1",
        "display_name": "Claude Haiku 1 (Fast)",
        "owned_by": "antigravity",
        "description": "Fastest responses for daily quick tasks (claude-haiku-1 -> gemini-3.8-flash-tiered)",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 6,
    },
    {
        "id": "claude-haiku-2",
        "display_name": "Claude Haiku 2 (Pro Agent)",
        "owned_by": "antigravity",
        "description": "claude-haiku-2 -> gemini-pro-agent",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 7,
    },
    {
        "id": "claude-haiku-3",
        "display_name": "Claude Haiku 3",
        "owned_by": "antigravity",
        "description": "claude-haiku-3 -> gemini-3.7-flash-tiered",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 8,
    },
    {
        "id": "gemini-4-argon-high",
        "display_name": "Gemini 4 Argon (High)",
        "owned_by": "anthropic",
        "description": "High-reasoning Gemini 4 Argon model",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 9,
    },
    {
        "id": "gemini-4-argon-medium",
        "display_name": "Gemini 4 Argon (Medium)",
        "owned_by": "anthropic",
        "description": "Balanced Gemini 4 Argon model",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 10,
    },
    {
        "id": "gemini-4-argon-low",
        "display_name": "Gemini 4 Argon (Low)",
        "owned_by": "anthropic",
        "description": "Low-latency Gemini 4 Argon model",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 11,
    },
    {
        "id": "gemini-3.8-flash-high",
        "display_name": "Gemini 3.8 Flash (High)",
        "owned_by": "anthropic",
        "description": "High-capability Gemini 3.8 Flash",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 12,
    },
    {
        "id": "gemini-3.8-flash-medium",
        "display_name": "Gemini 3.8 Flash (Medium)",
        "owned_by": "anthropic",
        "description": "Medium Gemini 3.8 Flash",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 13,
    },
    {
        "id": "gemini-3.8-flash-low",
        "display_name": "Gemini 3.8 Flash (Low)",
        "owned_by": "anthropic",
        "description": "Fast Gemini 3.8 Flash",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 14,
    },
    {
        "id": "gemini-3.8-flash-tiered",
        "display_name": "Gemini 3.8 Flash (Tiered)",
        "owned_by": "anthropic",
        "description": "gemini-3.8-flash-tiered",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 15,
    },
    {
        "id": "gemini-3.5-flash-lite",
        "display_name": "Gemini 3.5 Flash Lite",
        "owned_by": "anthropic",
        "description": "Ultra-lightweight Flash model",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 16,
    },
    {
        "id": "gemini-3.1-pro-high",
        "display_name": "Gemini 3.1 Pro (High)",
        "owned_by": "antigravity",
        "description": "gemini-3.1-pro-high -> gemini-pro-agent",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 17,
    },
    {
        "id": "Fable 5 argon",
        "display_name": "Fable 5 Argon",
        "owned_by": "antigravity",
        "description": "Fable 5 argon -> gemini-4-argon-high",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 18,
    },
    {
        "id": "Opus 5 - 3.8 flash",
        "display_name": "Opus 5 (3.8 Flash)",
        "owned_by": "antigravity",
        "description": "Opus 5 - 3.8 flash -> gemini-3.8-flash-tiered",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 19,
    },
]

DEFAULT_SEED_USERS: List[Dict[str, Any]] = [
    {
        "id": "019a5000-0000-7000-8000-000000000001",
        "username": os.getenv("ADMIN_USERNAME", "admin").strip().lower(),
        "email": "admin@claude.local",
        "full_name": "System Administrator",
        "raw_password": os.getenv("ADMIN_PASSWORD", "admin123").strip(),
        "role": "admin",
        "allowed_models": ["*"],
        "default_model": "claude-sonnet-4-6",
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "id": "019a5000-0000-7000-8000-000000000002",
        "username": "pro_user",
        "email": "pro@claude.local",
        "full_name": "Claude Pro User",
        "raw_password": "ProUser2026!",
        "role": "user",
        "allowed_models": [
            "claude-sonnet-4-6",
            "claude-opus-4-6-thinking",
            "claude-opus-4-6",
            "claude-haiku-1",
            "gemini-4-argon-high",
            "gemini-4-argon-medium",
            "gemini-3.8-flash-high",
        ],
        "default_model": "claude-sonnet-4-6",
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "id": "019a5000-0000-7000-8000-000000000003",
        "username": "fast_user",
        "email": "fast@claude.local",
        "full_name": "Claude Fast Daily User",
        "raw_password": "FastUser2026!",
        "role": "user",
        "allowed_models": [
            "claude-haiku-1",
            "claude-haiku-2",
            "claude-haiku-3",
            "gemini-3.8-flash-medium",
            "gemini-3.8-flash-low",
            "gemini-3.5-flash-lite",
        ],
        "default_model": "claude-haiku-1",
        "allowed_tools": ["*"],
        "is_active": True,
    },
]

DEFAULT_SEED_KEYS: List[Dict[str, Any]] = [
    {
        "user_id": "019a5000-0000-7000-8000-000000000001",
        "name": "Master Admin Key",
        "key_value": "sk-claude-admin-master-2026",
        "key_prefix": "sk-claude-admin",
        "role": "admin",
        "allowed_models": ["*"],
        "default_model": "claude-sonnet-4-6",
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "user_id": "019a5000-0000-7000-8000-000000000002",
        "name": "Claude Pro Workspace Key (Flagship Models)",
        "key_value": "sk-claude-pro-user-2026",
        "key_prefix": "sk-claude-pro",
        "role": "user",
        "allowed_models": [
            "claude-sonnet-4-6",
            "claude-opus-4-6-thinking",
            "claude-opus-4-6",
            "claude-haiku-1",
            "gemini-4-argon-high",
            "gemini-4-argon-medium",
            "gemini-3.8-flash-high",
        ],
        "default_model": "claude-sonnet-4-6",
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "user_id": "019a5000-0000-7000-8000-000000000003",
        "name": "Claude Fast Daily Key (Haiku & Flash)",
        "key_value": "sk-claude-fast-user-2026",
        "key_prefix": "sk-claude-fast",
        "role": "user",
        "allowed_models": [
            "claude-haiku-1",
            "claude-haiku-2",
            "claude-haiku-3",
            "gemini-3.8-flash-medium",
            "gemini-3.8-flash-low",
            "gemini-3.5-flash-lite",
        ],
        "default_model": "claude-haiku-1",
        "allowed_tools": ["*"],
        "is_active": True,
    },
]

# In-memory stores (used when DB is offline and kept synchronized)
_MEMORY_MODELS: Dict[str, Dict[str, Any]] = {m["id"]: dict(m) for m in DEFAULT_UPSTREAM_MODELS}
_MEMORY_USERS: Dict[str, Dict[str, Any]] = {}
_MEMORY_SESSIONS: Dict[str, Dict[str, Any]] = {}  # keyed by session id
_MEMORY_KEYS: Dict[str, Dict[str, Any]] = {}
_SEEDED = False
_POSTGRES_ONLINE: Optional[bool] = None


def _init_memory_seeds() -> None:
    if _MEMORY_USERS:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    for u in DEFAULT_SEED_USERS:
        _MEMORY_USERS[u["id"]] = {
            "id": u["id"],
            "username": u["username"],
            "email": u["email"],
            "full_name": u["full_name"],
            "password_hash": hash_password(u["raw_password"]),
            "role": u["role"],
            "allowed_models": list(u["allowed_models"]),
            "default_model": u["default_model"],
            "allowed_tools": list(u["allowed_tools"]),
            "is_active": bool(u["is_active"]),
            "failed_login_attempts": 0,
            "locked_until": None,
            "last_login_at": None,
            "created_at": now_iso,
        }
    for k in DEFAULT_SEED_KEYS:
        _MEMORY_KEYS[k["key_value"]] = {
            "id": uuid7_str(),
            **k,
            "key_hash": hash_token_sha256(k["key_value"]),
            "usage_count": 0,
            "last_used_at": None,
            "created_at": now_iso,
        }


_init_memory_seeds()


def _is_db_online() -> bool:
    global _POSTGRES_ONLINE
    if _POSTGRES_ONLINE is not None:
        return _POSTGRES_ONLINE
    import socket

    try:
        with socket.create_connection((settings.pg_host, int(settings.pg_port)), timeout=0.8):
            _POSTGRES_ONLINE = True
            return True
    except Exception:
        _POSTGRES_ONLINE = False
        return False


def get_upstream_base_url() -> str:
    """Resolve the upstream LLM proxy base URL (e.g., http://localhost:8080)."""
    raw = (
        os.getenv("UPSTREAM_PROXY_URL")
        or settings.anthropic_api_url
        or settings.openai_api_base
        or "http://localhost:8080"
    )
    normalized = normalize_host_url(raw) or "http://localhost:8080"
    return normalized.rstrip("/").removesuffix("/v1")


def _infer_display_name(model_id: str, description: str) -> str:
    for preset in DEFAULT_UPSTREAM_MODELS:
        if preset["id"] == model_id:
            return preset["display_name"]
    if description and "->" not in description and description != model_id:
        return description
    return model_id.replace("-", " ").title()


def _infer_supports_thinking(model_id: str, description: str) -> bool:
    combined = f"{model_id} {description}".lower()
    return any(
        kw in combined
        for kw in ("thinking", "opus", "sonnet-4", "argon-high", "argon-medium", "flash-high", "pro-high")
    )


async def fetch_live_models_from_proxy() -> List[Dict[str, Any]]:
    """Fetch live models from `http://localhost:8080/v1/models`."""
    base_url = get_upstream_base_url()
    candidate_urls = [
        f"{base_url}/v1/models",
        f"{base_url}/models",
        "http://localhost:8080/v1/models",
    ]
    seen = set()
    urls = []
    for u in candidate_urls:
        if u not in seen:
            seen.add(u)
            urls.append(u)

    async with httpx.AsyncClient(timeout=4.0) as client:
        for url in urls:
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    payload = resp.json()
                    raw_list = payload.get("data", []) if isinstance(payload, dict) else []
                    if raw_list and isinstance(raw_list, list):
                        discovered: List[Dict[str, Any]] = []
                        for idx, item in enumerate(raw_list, start=1):
                            if not isinstance(item, dict) or not item.get("id"):
                                continue
                            mid = str(item["id"]).strip()
                            desc = str(item.get("description") or mid).strip()
                            owned = str(item.get("owned_by") or "anthropic").strip()
                            discovered.append(
                                {
                                    "id": mid,
                                    "display_name": _infer_display_name(mid, desc),
                                    "owned_by": owned,
                                    "description": desc,
                                    "provider_type": settings.llm_provider or "claude",
                                    "supports_thinking": _infer_supports_thinking(mid, desc),
                                    "supports_vision": True,
                                    "is_enabled": True,
                                    "sort_order": idx,
                                }
                            )
                        if discovered:
                            return discovered
            except Exception as e:
                logger.debug(f"Could not fetch live models from {url}: {e}")

    return [dict(m) for m in DEFAULT_UPSTREAM_MODELS]


def ensure_seed_data_sync() -> None:
    """Ensure tables, tenant columns, default models, users, and API keys exist in PostgreSQL."""
    global _SEEDED
    _init_memory_seeds()
    if _SEEDED or not _is_db_online():
        return
    try:
        from sqlalchemy import text
        from app.database import Base, SessionLocal, engine
        from app.models import ApiKeyRecord, UpstreamModelConfig, User

        Base.metadata.create_all(bind=engine)

        # Safe non-destructive schema evolution for existing tables
        alter_statements = [
            "ALTER TABLE files ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE user_memories ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE daily_tasks ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE projects ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE custom_skills ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS key_hash VARCHAR(128)",
        ]
        with engine.begin() as conn:
            for stmt in alter_statements:
                try:
                    conn.execute(text(stmt))
                except Exception:
                    pass

        db = SessionLocal()
        try:
            existing_models = {m.id for m in db.query(UpstreamModelConfig).all()}
            for m in DEFAULT_UPSTREAM_MODELS:
                if m["id"] not in existing_models:
                    db.add(
                        UpstreamModelConfig(
                            id=m["id"],
                            display_name=m["display_name"],
                            owned_by=m.get("owned_by", "anthropic"),
                            description=m.get("description", ""),
                            provider_type="claude",
                            supports_thinking=bool(m.get("supports_thinking", False)),
                            supports_vision=bool(m.get("supports_vision", True)),
                            is_enabled=bool(m.get("is_enabled", True)),
                            sort_order=int(m.get("sort_order", 100)),
                        )
                    )

            existing_usernames = {u.username.lower() for u in db.query(User).all()}
            for u in DEFAULT_SEED_USERS:
                if u["username"].lower() not in existing_usernames:
                    db.add(
                        User(
                            id=u["id"],
                            username=u["username"].lower(),
                            email=u["email"].lower(),
                            full_name=u["full_name"],
                            password_hash=hash_password(u["raw_password"]),
                            role=u["role"],
                            allowed_models=u["allowed_models"],
                            default_model=u["default_model"],
                            allowed_tools=u["allowed_tools"],
                            is_active=u["is_active"],
                        )
                    )

            existing_keys = {k.key_value for k in db.query(ApiKeyRecord).all()}
            for k in DEFAULT_SEED_KEYS:
                if k["key_value"] not in existing_keys:
                    db.add(
                        ApiKeyRecord(
                            id=uuid7_str(),
                            user_id=k.get("user_id"),
                            name=k["name"],
                            key_value=k["key_value"],
                            key_hash=hash_token_sha256(k["key_value"]),
                            key_prefix=k["key_prefix"],
                            role=k["role"],
                            allowed_models=k["allowed_models"],
                            default_model=k["default_model"],
                            allowed_tools=k["allowed_tools"],
                            is_active=k["is_active"],
                        )
                    )
            db.commit()
            _SEEDED = True
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"DB seeding skipped (using in-memory fallback): {e}")


def list_all_models_sync(include_disabled: bool = False) -> List[Dict[str, Any]]:
    """Return all upstream models ordered by sort_order."""
    ensure_seed_data_sync()
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import UpstreamModelConfig

            db = SessionLocal()
            try:
                q = db.query(UpstreamModelConfig)
                if not include_disabled:
                    q = q.filter(UpstreamModelConfig.is_enabled.is_(True))
                rows = q.order_by(UpstreamModelConfig.sort_order.asc(), UpstreamModelConfig.id.asc()).all()
                if rows:
                    return [
                        {
                            "id": r.id,
                            "name": r.display_name,
                            "display_name": r.display_name,
                            "owned_by": r.owned_by or "anthropic",
                            "description": r.description or "",
                            "provider_type": r.provider_type or "claude",
                            "supports_thinking": bool(r.supports_thinking),
                            "supports_vision": bool(r.supports_vision),
                            "is_enabled": bool(r.is_enabled),
                            "sort_order": r.sort_order or 100,
                        }
                        for r in rows
                    ]
            finally:
                db.close()
        except Exception as e:
            logger.debug(f"Using in-memory models fallback: {e}")

    items = list(_MEMORY_MODELS.values())
    if not include_disabled:
        items = [m for m in items if m.get("is_enabled", True)]
    items.sort(key=lambda m: (m.get("sort_order", 100), m["id"]))
    return [{**m, "name": m["display_name"]} for m in items]


def _filter_models_for_entitlements(
    all_enabled_models: List[Dict[str, Any]],
    allowed_models: List[str],
    role: str,
    default_model: Optional[str],
) -> tuple[List[Dict[str, Any]], str]:
    allowed_list = allowed_models or ["*"]
    if "*" in allowed_list or role == "admin":
        filtered_models = all_enabled_models
    else:
        allowed_set = set(allowed_list)
        filtered_models = [m for m in all_enabled_models if m["id"] in allowed_set]

    resolved_default = default_model
    if not resolved_default or not any(m["id"] == resolved_default for m in filtered_models):
        resolved_default = filtered_models[0]["id"] if filtered_models else settings.llm_model
    return filtered_models, resolved_default


def _build_auth_profile_dict(
    user_dict: Dict[str, Any],
    all_enabled_models: List[Dict[str, Any]],
    access_token: Optional[str] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    allowed_list = user_dict.get("allowed_models") or ["*"]
    role = user_dict.get("role") or "user"
    filtered_models, default_m = _filter_models_for_entitlements(
        all_enabled_models,
        allowed_list,
        role,
        user_dict.get("default_model"),
    )
    display_name = (
        user_dict.get("full_name")
        or user_dict.get("name")
        or user_dict.get("username")
        or "Workspace User"
    )
    payload: Dict[str, Any] = {
        "valid": True,
        "id": str(user_dict["id"]),
        "user_id": str(user_dict["id"]),
        "username": user_dict.get("username") or "",
        "email": user_dict.get("email") or "",
        "full_name": display_name,
        "name": display_name,
        "role": role,
        "allowed_models": allowed_list,
        "default_model": default_m,
        "allowed_tools": user_dict.get("allowed_tools") or ["*"],
        "models": filtered_models,
    }
    if access_token:
        payload["access_token"] = access_token
        payload["token_type"] = "bearer"
        payload["expires_in"] = ACCESS_TOKEN_TTL_SECONDS
        # Expose `api_key` populated with the bearer token for backward compatibility with WS/FE payloads
        payload["api_key"] = access_token
    elif user_dict.get("api_key"):
        payload["api_key"] = user_dict["api_key"]
    if session_id:
        payload["session_id"] = session_id
    return payload


def _get_user_by_id_sync(user_id: str) -> Optional[Dict[str, Any]]:
    ensure_seed_data_sync()
    clean_id = (user_id or "").strip()
    if not clean_id:
        return None
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                u = db.query(User).filter(User.id == clean_id).first()
                if u:
                    return {
                        "id": u.id,
                        "username": u.username,
                        "email": u.email,
                        "full_name": u.full_name or u.username,
                        "password_hash": u.password_hash,
                        "role": u.role,
                        "allowed_models": u.allowed_models or ["*"],
                        "default_model": u.default_model,
                        "allowed_tools": u.allowed_tools or ["*"],
                        "is_active": bool(u.is_active),
                    }
        except Exception:
            pass
    return _MEMORY_USERS.get(clean_id)


def _is_session_revoked_sync(session_id: Optional[str]) -> bool:
    if not session_id:
        return False
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                rec = db.query(AuthSessionRecord).filter(AuthSessionRecord.id == session_id).first()
                if rec:
                    return bool(rec.is_revoked)
        except Exception:
            pass
    mem_sess = _MEMORY_SESSIONS.get(session_id)
    if mem_sess:
        return bool(mem_sess.get("is_revoked", False))
    return False


def verify_token_or_api_key(
    credential: Optional[str],
    increment_usage: bool = False,
) -> Dict[str, Any]:
    """Validate either a Bearer JWT Access Token OR a Personal/Enterprise API Key (`sk-claude-...`).

    Strictly rejects empty credentials (no anonymous fallback).
    """
    ensure_seed_data_sync()
    clean = (credential or "").strip()
    if clean.lower().startswith("bearer "):
        clean = clean[7:].strip()

    if not clean:
        return {
            "valid": False,
            "error": "Yêu cầu đăng nhập. Vui lòng đăng nhập để tiếp tục.",
        }

    all_enabled_models = list_all_models_sync(include_disabled=False)

    # Path A: JWT Access Token (header.payload.signature)
    if clean.count(".") == 2 and not clean.startswith("sk-"):
        try:
            claims = decode_access_token(clean)
            user_id = str(claims.get("sub") or "")
            sid = str(claims.get("sid") or "")
            if sid and _is_session_revoked_sync(sid):
                return {"valid": False, "error": "Phiên đăng nhập đã bị thu hồi. Vui lòng đăng nhập lại."}
            user_obj = _get_user_by_id_sync(user_id)
            if not user_obj:
                # Fallback to claims if user was created in memory
                user_obj = {
                    "id": user_id,
                    "username": claims.get("username") or "user",
                    "email": claims.get("email") or "",
                    "full_name": claims.get("full_name") or claims.get("username") or "User",
                    "role": claims.get("role") or "user",
                    "allowed_models": ["*"],
                    "default_model": "claude-sonnet-4-6",
                    "allowed_tools": ["*"],
                    "is_active": True,
                }
            if not user_obj.get("is_active", True):
                return {"valid": False, "error": "Tài khoản của bạn đã bị khóa bởi Quản trị viên."}
            return _build_auth_profile_dict(
                user_obj,
                all_enabled_models,
                access_token=clean,
                session_id=sid or None,
            )
        except ValueError as e:
            return {"valid": False, "error": str(e)}

    # Path B: API Key (`sk-claude-...`)
    key_hash = hash_token_sha256(clean)
    if _is_db_online():
        try:
            from sqlalchemy import or_
            from app.database import SessionLocal
            from app.models import ApiKeyRecord

            with SessionLocal() as db:
                rec = (
                    db.query(ApiKeyRecord)
                    .filter(
                        or_(
                            ApiKeyRecord.key_hash == key_hash,
                            ApiKeyRecord.key_value == clean,
                        )
                    )
                    .first()
                )
                if rec:
                    if not rec.is_active:
                        return {"valid": False, "error": "API Key đã bị vô hiệu hóa bởi Quản trị viên."}
                    if increment_usage:
                        rec.usage_count = (rec.usage_count or 0) + 1
                        rec.last_used_at = datetime.now(timezone.utc)
                        db.commit()

                    owner_id = rec.user_id or rec.id
                    filtered_models, default_m = _filter_models_for_entitlements(
                        all_enabled_models,
                        rec.allowed_models or ["*"],
                        rec.role,
                        rec.default_model,
                    )
                    return {
                        "valid": True,
                        "id": str(owner_id),
                        "user_id": str(owner_id),
                        "key_id": str(rec.id),
                        "username": rec.name.lower().replace(" ", "_"),
                        "email": "",
                        "full_name": rec.name,
                        "name": rec.name,
                        "api_key": rec.key_value,
                        "role": rec.role,
                        "allowed_models": rec.allowed_models or ["*"],
                        "default_model": default_m,
                        "allowed_tools": rec.allowed_tools or ["*"],
                        "usage_count": rec.usage_count or 0,
                        "models": filtered_models,
                    }
        except Exception as e:
            logger.debug(f"DB API key lookup fallback to memory: {e}")

    mem = _MEMORY_KEYS.get(clean)
    if not mem:
        for candidate in _MEMORY_KEYS.values():
            if candidate.get("key_hash") == key_hash:
                mem = candidate
                break

    if mem:
        if not mem.get("is_active", True):
            return {"valid": False, "error": "API Key đã bị vô hiệu hóa bởi Quản trị viên."}
        if increment_usage:
            mem["usage_count"] = (mem.get("usage_count") or 0) + 1
            mem["last_used_at"] = datetime.now(timezone.utc).isoformat()
        owner_id = mem.get("user_id") or mem["id"]
        filtered_models, default_m = _filter_models_for_entitlements(
            all_enabled_models,
            mem.get("allowed_models") or ["*"],
            mem.get("role") or "user",
            mem.get("default_model"),
        )
        return {
            "valid": True,
            "id": str(owner_id),
            "user_id": str(owner_id),
            "key_id": str(mem["id"]),
            "username": mem["name"].lower().replace(" ", "_"),
            "email": "",
            "full_name": mem["name"],
            "name": mem["name"],
            "api_key": mem["key_value"],
            "role": mem["role"],
            "allowed_models": mem.get("allowed_models") or ["*"],
            "default_model": default_m,
            "allowed_tools": mem.get("allowed_tools") or ["*"],
            "usage_count": mem.get("usage_count", 0),
            "models": filtered_models,
        }

    return {
        "valid": False,
        "error": "Thông tin xác thực hoặc API Key không hợp lệ.",
    }


def verify_api_key_and_resolve_models(
    api_key: Optional[str],
    increment_usage: bool = False,
) -> Dict[str, Any]:
    """Validate a JWT Access Token or API Key (Zero-Trust: empty keys are rejected)."""
    return verify_token_or_api_key(api_key, increment_usage=increment_usage)


def resolve_user_from_refresh_cookie(raw_refresh_token: str) -> Optional[Dict[str, Any]]:
    """Resolve user profile from an active (unrevoked, unexpired) refresh token cookie for same-origin `<img>` requests."""
    clean_rt = (raw_refresh_token or "").strip()
    if not clean_rt:
        return None
    rt_hash = hash_token_sha256(clean_rt)
    now = datetime.now(timezone.utc)
    all_enabled_models = list_all_models_sync(include_disabled=False)

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                sess = (
                    db.query(AuthSessionRecord)
                    .filter(
                        AuthSessionRecord.refresh_token_hash == rt_hash,
                        AuthSessionRecord.is_revoked.is_(False),
                    )
                    .first()
                )
                if sess:
                    exp = sess.expires_at
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                    if exp > now:
                        u = _get_user_by_id_sync(sess.user_id)
                        if u and u.get("is_active", True):
                            return _build_auth_profile_dict(u, all_enabled_models, session_id=sess.id)
        except Exception:
            pass

    for sess in _MEMORY_SESSIONS.values():
        if sess.get("refresh_token_hash") == rt_hash and not sess.get("is_revoked", False):
            exp = sess.get("expires_at")
            if isinstance(exp, datetime) and exp > now:
                u = _MEMORY_USERS.get(sess["user_id"])
                if u and u.get("is_active", True):
                    return _build_auth_profile_dict(u, all_enabled_models, session_id=sess["id"])
    return None


def extract_api_key_from_headers(
    x_api_key: Optional[str] = None,
    authorization: Optional[str] = None,
    query_key: Optional[str] = None,
) -> Optional[str]:
    if authorization and authorization.strip():
        auth = authorization.strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return auth
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if query_key and query_key.strip():
        return query_key.strip()
    return None


def _create_session_and_set_cookie(
    response: Response,
    request: Optional[Request],
    user_dict: Dict[str, Any],
    token_family_id: Optional[str] = None,
) -> tuple[str, str]:
    """Create a new AuthSessionRecord, set the HttpOnly refresh cookie, and return `(access_token, session_id)`."""
    session_id = uuid7_str()
    family_id = token_family_id or uuid7_str()
    raw_rt, rt_hash = generate_refresh_token()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=REFRESH_TOKEN_TTL_DAYS)
    ua = (request.headers.get("user-agent") or "")[:500] if request else ""
    ip = (request.client.host if (request and request.client) else "")[:64]

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                db.add(
                    AuthSessionRecord(
                        id=session_id,
                        user_id=str(user_dict["id"]),
                        token_family_id=family_id,
                        refresh_token_hash=rt_hash,
                        user_agent=ua,
                        ip_address=ip,
                        is_revoked=False,
                        expires_at=expires_at,
                    )
                )
                db.commit()
        except Exception as e:
            logger.debug(f"AuthSession stored in memory fallback: {e}")

    _MEMORY_SESSIONS[session_id] = {
        "id": session_id,
        "user_id": str(user_dict["id"]),
        "token_family_id": family_id,
        "refresh_token_hash": rt_hash,
        "user_agent": ua,
        "ip_address": ip,
        "is_revoked": False,
        "expires_at": expires_at,
        "created_at": now.isoformat(),
        "rotated_at": None,
    }

    access_token, _ = create_access_token(user_dict, session_id=session_id)

    is_secure = os.getenv("COOKIE_SECURE", "false").lower() == "true"
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_rt,
        max_age=REFRESH_TOKEN_TTL_DAYS * 86400,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        path="/",
    )
    return access_token, session_id


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/")


# =====================================================================
# Schemas
# =====================================================================


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    username: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: Optional[str] = Field(default="", max_length=200)


class LoginRequest(BaseModel):
    identifier: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    api_key: Optional[str] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)


class AdminCreateUserRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    username: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: Optional[str] = ""
    role: str = Field(default="user", description="'user' or 'admin'")
    allowed_models: List[str] = Field(default_factory=lambda: ["*"])
    default_model: Optional[str] = "claude-sonnet-4-6"
    is_active: bool = True


class AdminUpdateUserRequest(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    allowed_models: Optional[List[str]] = None
    default_model: Optional[str] = None
    allowed_tools: Optional[List[str]] = None
    is_active: Optional[bool] = None
    unlock_account: Optional[bool] = None
    new_password: Optional[str] = None


class CreateApiKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    role: str = Field(default="user", description="'user' or 'admin'")
    allowed_models: List[str] = Field(default_factory=lambda: ["*"])
    default_model: Optional[str] = "claude-sonnet-4-6"
    allowed_tools: List[str] = Field(default_factory=lambda: ["*"])
    custom_key: Optional[str] = None


class UpdateApiKeyRequest(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    allowed_models: Optional[List[str]] = None
    default_model: Optional[str] = None
    allowed_tools: Optional[List[str]] = None
    is_active: Optional[bool] = None


class UpdateModelConfigRequest(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    supports_thinking: Optional[bool] = None
    supports_vision: Optional[bool] = None
    is_enabled: Optional[bool] = None
    sort_order: Optional[int] = None


class UpdateUpstreamSettingsRequest(BaseModel):
    upstream_url: Optional[str] = None
    default_model: Optional[str] = None
    temperature: Optional[float] = None


# =====================================================================
# Auth Endpoints
# =====================================================================


@router.post("/auth/register")
async def register_user(
    req: RegisterRequest,
    request: Request,
    response: Response,
):
    """Self-register a new User account with Argon2id password hashing and automatic session creation."""
    ensure_seed_data_sync()

    clean_email = (req.email or "").strip().lower()
    clean_username = re.sub(r"[^a-z0-9_.\-]", "", (req.username or "").strip().lower())
    clean_name = (req.full_name or "").strip() or clean_username

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        raise HTTPException(status_code=400, detail="Địa chỉ Email không hợp lệ.")
    if len(clean_username) < 2:
        raise HTTPException(
            status_code=400,
            detail="Username phải có ít nhất 2 ký tự (chỉ gồm chữ thường, số, dấu chấm, gạch dưới hoặc gạch ngang).",
        )

    pw_err = validate_password_strength(req.password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    pw_hash = hash_password(req.password)
    new_user_id = uuid7_str()
    now = datetime.now(timezone.utc)

    user_dict: Dict[str, Any] = {
        "id": new_user_id,
        "username": clean_username,
        "email": clean_email,
        "full_name": clean_name,
        "password_hash": pw_hash,
        "role": "user",
        "allowed_models": ["*"],
        "default_model": "claude-sonnet-4-6",
        "allowed_tools": ["*"],
        "is_active": True,
        "failed_login_attempts": 0,
        "locked_until": None,
        "last_login_at": now.isoformat(),
        "created_at": now.isoformat(),
    }

    if _is_db_online():
        try:
            from sqlalchemy import or_
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                existing = (
                    db.query(User)
                    .filter(
                        or_(
                            User.email == clean_email,
                            User.username == clean_username,
                        )
                    )
                    .first()
                )
                if existing:
                    if existing.email == clean_email:
                        raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
                    raise HTTPException(status_code=409, detail="Username này đã tồn tại.")

                db_user = User(
                    id=new_user_id,
                    email=clean_email,
                    username=clean_username,
                    full_name=clean_name,
                    password_hash=pw_hash,
                    role="user",
                    allowed_models=["*"],
                    default_model="claude-sonnet-4-6",
                    allowed_tools=["*"],
                    is_active=True,
                    failed_login_attempts=0,
                    last_login_at=now,
                )
                db.add(db_user)
                db.commit()
        except HTTPException:
            raise
        except Exception as e:
            logger.debug(f"DB registration fallback to memory: {e}")

    for u in _MEMORY_USERS.values():
        if u["email"].lower() == clean_email and u["id"] != new_user_id:
            raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
        if u["username"].lower() == clean_username and u["id"] != new_user_id:
            raise HTTPException(status_code=409, detail="Username này đã tồn tại.")

    _MEMORY_USERS[new_user_id] = user_dict

    all_enabled_models = list_all_models_sync(include_disabled=False)
    access_token, session_id = _create_session_and_set_cookie(response, request, user_dict)
    return _build_auth_profile_dict(
        user_dict,
        all_enabled_models,
        access_token=access_token,
        session_id=session_id,
    )


@router.post("/auth/login")
async def login(
    req: LoginRequest,
    request: Request,
    response: Response,
):
    """Authenticate via Email/Username + Password (Argon2id + Lockout protection) OR Personal API Key."""
    ensure_seed_data_sync()
    all_enabled_models = list_all_models_sync(include_disabled=False)

    ident = (req.identifier or req.username or req.email or "").strip().lower()

    # Mode 1: Email / Username + Password login
    if ident or req.password is not None:
        if not ident or not req.password:
            raise HTTPException(status_code=400, detail="Vui lòng nhập đầy đủ tài khoản (Email/Username) và mật khẩu.")

        now = datetime.now(timezone.utc)

        if _is_db_online():
            try:
                from sqlalchemy import or_
                from app.database import SessionLocal
                from app.models import User

                with SessionLocal() as db:
                    u = (
                        db.query(User)
                        .filter(or_(User.username == ident, User.email == ident))
                        .first()
                    )
                    if u:
                        if not u.is_active:
                            raise HTTPException(status_code=403, detail="Tài khoản của bạn đã bị khóa bởi Quản trị viên.")
                        if u.locked_until:
                            lu = u.locked_until
                            if lu.tzinfo is None:
                                lu = lu.replace(tzinfo=timezone.utc)
                            if lu > now:
                                rem_min = max(1, int((lu - now).total_seconds() // 60) + 1)
                                raise HTTPException(
                                    status_code=423,
                                    detail=f"Tài khoản đang bị tạm khóa do nhập sai mật khẩu quá {MAX_FAILED_LOGIN_ATTEMPTS} lần. Vui lòng thử lại sau {rem_min} phút.",
                                )
                        valid_pw, needs_rehash = verify_password(req.password, u.password_hash)
                        if not valid_pw:
                            u.failed_login_attempts = (u.failed_login_attempts or 0) + 1
                            if u.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                                u.locked_until = now + timedelta(minutes=ACCOUNT_LOCKOUT_MINUTES)
                                db.commit()
                                raise HTTPException(
                                    status_code=423,
                                    detail=f"Tài khoản đã bị tạm khóa {ACCOUNT_LOCKOUT_MINUTES} phút do nhập sai mật khẩu {MAX_FAILED_LOGIN_ATTEMPTS} lần liên tiếp.",
                                )
                            db.commit()
                            raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không chính xác.")

                        # Valid login -> reset counters
                        u.failed_login_attempts = 0
                        u.locked_until = None
                        u.last_login_at = now
                        if needs_rehash:
                            u.password_hash = hash_password(req.password)
                        db.commit()
                        db.refresh(u)

                        user_dict = {
                            "id": u.id,
                            "username": u.username,
                            "email": u.email,
                            "full_name": u.full_name or u.username,
                            "role": u.role,
                            "allowed_models": u.allowed_models or ["*"],
                            "default_model": u.default_model,
                            "allowed_tools": u.allowed_tools or ["*"],
                            "is_active": bool(u.is_active),
                        }
                        _MEMORY_USERS[u.id] = {**user_dict, "password_hash": u.password_hash}
                        access_token, session_id = _create_session_and_set_cookie(response, request, user_dict)
                        return _build_auth_profile_dict(
                            user_dict,
                            all_enabled_models,
                            access_token=access_token,
                            session_id=session_id,
                        )
            except HTTPException:
                raise
            except Exception as e:
                logger.debug(f"DB login fallback to memory: {e}")

        # Memory lookup
        target_mem: Optional[Dict[str, Any]] = None
        for mu in _MEMORY_USERS.values():
            if mu["username"].lower() == ident or mu["email"].lower() == ident:
                target_mem = mu
                break

        if not target_mem:
            raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không chính xác.")

        if not target_mem.get("is_active", True):
            raise HTTPException(status_code=403, detail="Tài khoản của bạn đã bị khóa bởi Quản trị viên.")

        locked_until = target_mem.get("locked_until")
        if isinstance(locked_until, datetime) and locked_until > now:
            rem_min = max(1, int((locked_until - now).total_seconds() // 60) + 1)
            raise HTTPException(
                status_code=423,
                detail=f"Tài khoản đang bị tạm khóa do nhập sai mật khẩu quá {MAX_FAILED_LOGIN_ATTEMPTS} lần. Vui lòng thử lại sau {rem_min} phút.",
            )

        valid_pw, needs_rehash = verify_password(req.password, target_mem["password_hash"])
        if not valid_pw:
            attempts = int(target_mem.get("failed_login_attempts") or 0) + 1
            target_mem["failed_login_attempts"] = attempts
            if attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                target_mem["locked_until"] = now + timedelta(minutes=ACCOUNT_LOCKOUT_MINUTES)
                raise HTTPException(
                    status_code=423,
                    detail=f"Tài khoản đã bị tạm khóa {ACCOUNT_LOCKOUT_MINUTES} phút do nhập sai mật khẩu {MAX_FAILED_LOGIN_ATTEMPTS} lần liên tiếp.",
                )
            raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không chính xác.")

        target_mem["failed_login_attempts"] = 0
        target_mem["locked_until"] = None
        target_mem["last_login_at"] = now.isoformat()
        if needs_rehash:
            target_mem["password_hash"] = hash_password(req.password)

        access_token, session_id = _create_session_and_set_cookie(response, request, target_mem)
        return _build_auth_profile_dict(
            target_mem,
            all_enabled_models,
            access_token=access_token,
            session_id=session_id,
        )

    # Mode 2: Personal / Enterprise API Key login
    if not req.api_key or not req.api_key.strip():
        raise HTTPException(status_code=400, detail="Vui lòng nhập tài khoản/mật khẩu hoặc API Key để đăng nhập.")

    res = verify_token_or_api_key(req.api_key.strip(), increment_usage=False)
    if not res.get("valid"):
        raise HTTPException(status_code=401, detail=res.get("error", "API Key không hợp lệ."))

    # Issue a session cookie + JWT for API key sign-in as well so silent refresh works seamlessly
    access_token, session_id = _create_session_and_set_cookie(response, request, res)
    res["access_token"] = access_token
    res["session_id"] = session_id
    return res


@router.post("/auth/refresh")
async def refresh_access_token(
    request: Request,
    response: Response,
    req: Optional[RefreshTokenRequest] = None,
    refresh_cookie: Optional[str] = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
):
    """Rotate the HttpOnly Refresh Token (with Token Family Reuse Detection) and issue a new 15m JWT Access Token."""
    ensure_seed_data_sync()
    raw_token = (refresh_cookie or (req.refresh_token if req else None) or "").strip()
    if not raw_token:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Không tìm thấy phiên đăng nhập (Refresh Token). Vui lòng đăng nhập lại.")

    rt_hash = hash_token_sha256(raw_token)
    now = datetime.now(timezone.utc)
    all_enabled_models = list_all_models_sync(include_disabled=False)

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                sess = (
                    db.query(AuthSessionRecord)
                    .filter(AuthSessionRecord.refresh_token_hash == rt_hash)
                    .first()
                )
                if sess:
                    if sess.is_revoked:
                        # Token Reuse Detected! Revoke the entire token_family_id immediately.
                        db.query(AuthSessionRecord).filter(
                            AuthSessionRecord.token_family_id == sess.token_family_id
                        ).update({"is_revoked": True, "rotated_at": now})
                        db.commit()
                        for ms in _MEMORY_SESSIONS.values():
                            if ms.get("token_family_id") == sess.token_family_id:
                                ms["is_revoked"] = True
                        _clear_refresh_cookie(response)
                        raise HTTPException(
                            status_code=401,
                            detail="Phát hiện sử dụng lại Refresh Token cũ! Toàn bộ chuỗi phiên đã bị thu hồi để bảo vệ tài khoản.",
                        )

                    exp = sess.expires_at
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                    if exp < now:
                        sess.is_revoked = True
                        db.commit()
                        _clear_refresh_cookie(response)
                        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.")

                    user_obj = _get_user_by_id_sync(sess.user_id)
                    if not user_obj or not user_obj.get("is_active", True):
                        sess.is_revoked = True
                        db.commit()
                        _clear_refresh_cookie(response)
                        raise HTTPException(status_code=401, detail="Tài khoản không khả dụng hoặc đã bị khóa.")

                    # Rotate old token
                    sess.is_revoked = True
                    sess.rotated_at = now
                    family_id = sess.token_family_id
                    old_sid = sess.id
                    db.commit()
                    if old_sid in _MEMORY_SESSIONS:
                        _MEMORY_SESSIONS[old_sid]["is_revoked"] = True
                        _MEMORY_SESSIONS[old_sid]["rotated_at"] = now.isoformat()

                    access_token, new_sid = _create_session_and_set_cookie(
                        response,
                        request,
                        user_obj,
                        token_family_id=family_id,
                    )
                    return _build_auth_profile_dict(
                        user_obj,
                        all_enabled_models,
                        access_token=access_token,
                        session_id=new_sid,
                    )
        except HTTPException:
            raise
        except Exception as e:
            logger.debug(f"DB refresh fallback to memory: {e}")

    # Memory session lookup
    matched_sess: Optional[Dict[str, Any]] = None
    for ms in _MEMORY_SESSIONS.values():
        if ms.get("refresh_token_hash") == rt_hash:
            matched_sess = ms
            break

    if not matched_sess:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh Token không hợp lệ.")

    if matched_sess.get("is_revoked", False):
        fam_id = matched_sess.get("token_family_id")
        for ms in _MEMORY_SESSIONS.values():
            if ms.get("token_family_id") == fam_id:
                ms["is_revoked"] = True
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=401,
            detail="Phát hiện sử dụng lại Refresh Token cũ! Toàn bộ chuỗi phiên đã bị thu hồi để bảo vệ tài khoản.",
        )

    exp = matched_sess.get("expires_at")
    if isinstance(exp, datetime) and exp < now:
        matched_sess["is_revoked"] = True
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.")

    user_obj = _MEMORY_USERS.get(matched_sess["user_id"]) or _get_user_by_id_sync(matched_sess["user_id"])
    if not user_obj or not user_obj.get("is_active", True):
        matched_sess["is_revoked"] = True
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Tài khoản không khả dụng hoặc đã bị khóa.")

    matched_sess["is_revoked"] = True
    matched_sess["rotated_at"] = now.isoformat()
    family_id = matched_sess["token_family_id"]

    access_token, new_sid = _create_session_and_set_cookie(
        response,
        request,
        user_obj,
        token_family_id=family_id,
    )
    return _build_auth_profile_dict(
        user_obj,
        all_enabled_models,
        access_token=access_token,
        session_id=new_sid,
    )


@router.post("/auth/logout")
async def logout(
    response: Response,
    refresh_cookie: Optional[str] = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    authorization: Optional[str] = Header(default=None),
):
    """Revoke current session and clear the HttpOnly refresh cookie."""
    if refresh_cookie and refresh_cookie.strip():
        rt_hash = hash_token_sha256(refresh_cookie.strip())
        if _is_db_online():
            try:
                from app.database import SessionLocal
                from app.models import AuthSessionRecord

                with SessionLocal() as db:
                    db.query(AuthSessionRecord).filter(
                        AuthSessionRecord.refresh_token_hash == rt_hash
                    ).update({"is_revoked": True})
                    db.commit()
            except Exception:
                pass
        for ms in _MEMORY_SESSIONS.values():
            if ms.get("refresh_token_hash") == rt_hash:
                ms["is_revoked"] = True

    if authorization and authorization.lower().startswith("bearer "):
        try:
            claims = decode_access_token(authorization[7:].strip())
            sid = claims.get("sid")
            if sid:
                if _is_db_online():
                    try:
                        from app.database import SessionLocal
                        from app.models import AuthSessionRecord

                        with SessionLocal() as db:
                            db.query(AuthSessionRecord).filter(AuthSessionRecord.id == sid).update(
                                {"is_revoked": True}
                            )
                            db.commit()
                    except Exception:
                        pass
                if sid in _MEMORY_SESSIONS:
                    _MEMORY_SESSIONS[sid]["is_revoked"] = True
        except Exception:
            pass

    _clear_refresh_cookie(response)
    return {"logged_out": True}


@router.post("/auth/logout-all")
async def logout_all_sessions(
    response: Response,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Revoke all active login sessions across all devices for the current user."""
    uid = str(current_user["id"])
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                db.query(AuthSessionRecord).filter(AuthSessionRecord.user_id == uid).update(
                    {"is_revoked": True}
                )
                db.commit()
        except Exception:
            pass
    for ms in _MEMORY_SESSIONS.values():
        if ms.get("user_id") == uid:
            ms["is_revoked"] = True

    _clear_refresh_cookie(response)
    return {"logged_out_all": True}


@router.get("/auth/me")
async def get_current_user_profile(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Verify current authenticated session and return user profile + allowed models."""
    return current_user


@router.get("/auth/sessions")
async def list_my_sessions(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List active login sessions for the current user."""
    uid = str(current_user["id"])
    current_sid = current_user.get("session_id")
    now = datetime.now(timezone.utc)

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                rows = (
                    db.query(AuthSessionRecord)
                    .filter(
                        AuthSessionRecord.user_id == uid,
                        AuthSessionRecord.is_revoked.is_(False),
                    )
                    .order_by(AuthSessionRecord.created_at.desc())
                    .all()
                )
                return {
                    "sessions": [
                        {
                            "id": r.id,
                            "user_agent": r.user_agent or "Browser Session",
                            "ip_address": r.ip_address or "127.0.0.1",
                            "created_at": r.created_at.isoformat() if r.created_at else None,
                            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                            "is_current": r.id == current_sid,
                        }
                        for r in rows
                        if (r.expires_at.replace(tzinfo=timezone.utc) if r.expires_at.tzinfo is None else r.expires_at) > now
                    ]
                }
        except Exception:
            pass

    active = [
        {
            "id": s["id"],
            "user_agent": s.get("user_agent") or "Browser Session",
            "ip_address": s.get("ip_address") or "127.0.0.1",
            "created_at": s.get("created_at"),
            "expires_at": s["expires_at"].isoformat() if isinstance(s.get("expires_at"), datetime) else None,
            "is_current": s["id"] == current_sid,
        }
        for s in _MEMORY_SESSIONS.values()
        if s.get("user_id") == uid and not s.get("is_revoked", False)
    ]
    return {"sessions": active}


@router.delete("/auth/sessions/{session_id}")
async def revoke_my_session(
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Revoke a specific device session owned by the current user."""
    uid = str(current_user["id"])
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                rec = (
                    db.query(AuthSessionRecord)
                    .filter(AuthSessionRecord.id == session_id, AuthSessionRecord.user_id == uid)
                    .first()
                )
                if rec:
                    rec.is_revoked = True
                    db.commit()
        except Exception:
            pass

    if session_id in _MEMORY_SESSIONS and _MEMORY_SESSIONS[session_id].get("user_id") == uid:
        _MEMORY_SESSIONS[session_id]["is_revoked"] = True
    return {"revoked": True, "session_id": session_id}


@router.post("/auth/change-password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Change the authenticated user's password and revoke other sessions."""
    uid = str(current_user["id"])
    pw_err = validate_password_strength(req.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    new_hash = hash_password(req.new_password)

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                u = db.query(User).filter(User.id == uid).first()
                if u:
                    ok, _ = verify_password(req.current_password, u.password_hash)
                    if not ok:
                        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không chính xác.")
                    u.password_hash = new_hash
                    db.commit()
                    if uid in _MEMORY_USERS:
                        _MEMORY_USERS[uid]["password_hash"] = new_hash
                    return {"updated": True}
        except HTTPException:
            raise
        except Exception:
            pass

    mem_u = _MEMORY_USERS.get(uid)
    if not mem_u:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    ok, _ = verify_password(req.current_password, mem_u["password_hash"])
    if not ok:
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không chính xác.")
    mem_u["password_hash"] = new_hash
    return {"updated": True}


# =====================================================================
# Admin Console Endpoints (Protected by require_admin)
# =====================================================================


@router.get("/admin/overview")
async def admin_overview(_admin: Dict[str, Any] = Depends(require_admin)):
    """Return comprehensive system metrics for the Admin Console dashboard."""
    ensure_seed_data_sync()
    models = list_all_models_sync(include_disabled=True)
    enabled_models = [m for m in models if m.get("is_enabled", True)]

    total_users = len(_MEMORY_USERS)
    active_users = sum(1 for u in _MEMORY_USERS.values() if u.get("is_active", True))
    total_keys = len(_MEMORY_KEYS)
    active_keys = sum(1 for k in _MEMORY_KEYS.values() if k.get("is_active", True))
    total_requests = sum((k.get("usage_count") or 0) for k in _MEMORY_KEYS.values())
    indexed_files = 0
    memories_count = 0
    tasks_count = 0
    projects_count = 0
    custom_skills_count = 0

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import (
                ApiKeyRecord,
                CustomSkill,
                DailyTask,
                ProjectWorkspace,
                StorageFile,
                User,
                UserMemory,
            )

            with SessionLocal() as db:
                users = db.query(User).all()
                total_users = len(users)
                active_users = sum(1 for u in users if u.is_active)
                keys = db.query(ApiKeyRecord).all()
                total_keys = len(keys)
                active_keys = sum(1 for k in keys if k.is_active)
                total_requests = sum((k.usage_count or 0) for k in keys)
                indexed_files = db.query(StorageFile).filter(StorageFile.status != "deleted").count()
                memories_count = db.query(UserMemory).count()
                tasks_count = db.query(DailyTask).count()
                projects_count = db.query(ProjectWorkspace).count()
                custom_skills_count = db.query(CustomSkill).count()
        except Exception:
            pass

    return {
        "upstream_url": get_upstream_base_url(),
        "default_model": settings.llm_model,
        "total_models": len(models),
        "enabled_models": len(enabled_models),
        "total_users": total_users,
        "active_users": active_users,
        "total_keys": total_keys,
        "active_keys": active_keys,
        "total_requests": total_requests,
        "indexed_files": indexed_files,
        "memories_count": memories_count,
        "tasks_count": tasks_count,
        "projects_count": projects_count,
        "custom_skills_count": custom_skills_count,
    }


@router.get("/admin/users")
async def admin_list_users(_admin: Dict[str, Any] = Depends(require_admin)):
    """List all registered users for Admin governance."""
    ensure_seed_data_sync()
    now = datetime.now(timezone.utc)
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                rows = db.query(User).order_by(User.created_at.desc()).all()
                return {
                    "users": [
                        {
                            "id": r.id,
                            "username": r.username,
                            "email": r.email,
                            "full_name": r.full_name or r.username,
                            "role": r.role,
                            "allowed_models": r.allowed_models or ["*"],
                            "default_model": r.default_model or "claude-sonnet-4-6",
                            "allowed_tools": r.allowed_tools or ["*"],
                            "is_active": bool(r.is_active),
                            "failed_login_attempts": r.failed_login_attempts or 0,
                            "is_locked": bool(
                                r.locked_until
                                and (
                                    r.locked_until.replace(tzinfo=timezone.utc)
                                    if r.locked_until.tzinfo is None
                                    else r.locked_until
                                )
                                > now
                            ),
                            "last_login_at": r.last_login_at.isoformat() if r.last_login_at else None,
                            "created_at": r.created_at.isoformat() if r.created_at else None,
                        }
                        for r in rows
                    ]
                }
        except Exception:
            pass

    users_list = []
    for u in _MEMORY_USERS.values():
        lu = u.get("locked_until")
        users_list.append(
            {
                "id": u["id"],
                "username": u["username"],
                "email": u["email"],
                "full_name": u.get("full_name") or u["username"],
                "role": u["role"],
                "allowed_models": u.get("allowed_models") or ["*"],
                "default_model": u.get("default_model") or "claude-sonnet-4-6",
                "allowed_tools": u.get("allowed_tools") or ["*"],
                "is_active": bool(u.get("is_active", True)),
                "failed_login_attempts": u.get("failed_login_attempts") or 0,
                "is_locked": bool(isinstance(lu, datetime) and lu > now),
                "last_login_at": u.get("last_login_at"),
                "created_at": u.get("created_at"),
            }
        )
    return {"users": users_list}


@router.post("/admin/users")
async def admin_create_user(
    req: AdminCreateUserRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Create a new User or Admin account from the Admin Console."""
    ensure_seed_data_sync()
    clean_email = (req.email or "").strip().lower()
    clean_username = re.sub(r"[^a-z0-9_.\-]", "", (req.username or "").strip().lower())
    clean_name = (req.full_name or "").strip() or clean_username

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        raise HTTPException(status_code=400, detail="Địa chỉ Email không hợp lệ.")
    if len(clean_username) < 2:
        raise HTTPException(status_code=400, detail="Username phải có ít nhất 2 ký tự.")
    pw_err = validate_password_strength(req.password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    role = "admin" if req.role == "admin" else "user"
    allowed_models = req.allowed_models if req.allowed_models else ["*"]
    default_model = req.default_model or (
        allowed_models[0] if allowed_models and allowed_models[0] != "*" else "claude-sonnet-4-6"
    )
    pw_hash = hash_password(req.password)
    new_id = uuid7_str()
    now = datetime.now(timezone.utc)

    if _is_db_online():
        try:
            from sqlalchemy import or_
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                existing = (
                    db.query(User)
                    .filter(or_(User.email == clean_email, User.username == clean_username))
                    .first()
                )
                if existing:
                    raise HTTPException(status_code=409, detail="Email hoặc Username đã tồn tại.")
                u = User(
                    id=new_id,
                    email=clean_email,
                    username=clean_username,
                    full_name=clean_name,
                    password_hash=pw_hash,
                    role=role,
                    allowed_models=allowed_models,
                    default_model=default_model,
                    allowed_tools=["*"],
                    is_active=bool(req.is_active),
                )
                db.add(u)
                db.commit()
        except HTTPException:
            raise
        except Exception:
            pass

    for u in _MEMORY_USERS.values():
        if u["email"].lower() == clean_email or u["username"].lower() == clean_username:
            if u["id"] != new_id:
                raise HTTPException(status_code=409, detail="Email hoặc Username đã tồn tại.")

    user_dict = {
        "id": new_id,
        "username": clean_username,
        "email": clean_email,
        "full_name": clean_name,
        "password_hash": pw_hash,
        "role": role,
        "allowed_models": allowed_models,
        "default_model": default_model,
        "allowed_tools": ["*"],
        "is_active": bool(req.is_active),
        "failed_login_attempts": 0,
        "locked_until": None,
        "last_login_at": None,
        "created_at": now.isoformat(),
    }
    _MEMORY_USERS[new_id] = user_dict
    return {k: v for k, v in user_dict.items() if k != "password_hash"}


@router.patch("/admin/users/{user_id}")
async def admin_update_user(
    user_id: str,
    req: AdminUpdateUserRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Update a user's role, model entitlements, active status, brute-force lock, or password."""
    ensure_seed_data_sync()
    clean_id = user_id.strip()

    new_pw_hash: Optional[str] = None
    if req.new_password:
        pw_err = validate_password_strength(req.new_password)
        if pw_err:
            raise HTTPException(status_code=400, detail=pw_err)
        new_pw_hash = hash_password(req.new_password)

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                u = db.query(User).filter(User.id == clean_id).first()
                if not u:
                    raise HTTPException(status_code=404, detail=f"User '{clean_id}' not found")
                if req.full_name is not None:
                    u.full_name = req.full_name.strip()
                if req.email is not None:
                    u.email = req.email.strip().lower()
                if req.role is not None:
                    u.role = "admin" if req.role == "admin" else "user"
                if req.allowed_models is not None:
                    u.allowed_models = req.allowed_models
                if req.default_model is not None:
                    u.default_model = req.default_model
                if req.allowed_tools is not None:
                    u.allowed_tools = req.allowed_tools
                if req.is_active is not None:
                    u.is_active = bool(req.is_active)
                if req.unlock_account:
                    u.failed_login_attempts = 0
                    u.locked_until = None
                if new_pw_hash:
                    u.password_hash = new_pw_hash
                db.commit()
                db.refresh(u)
                if clean_id in _MEMORY_USERS:
                    _MEMORY_USERS[clean_id].update(
                        {
                            "full_name": u.full_name,
                            "email": u.email,
                            "role": u.role,
                            "allowed_models": u.allowed_models,
                            "default_model": u.default_model,
                            "is_active": bool(u.is_active),
                        }
                    )
                    if req.unlock_account:
                        _MEMORY_USERS[clean_id]["failed_login_attempts"] = 0
                        _MEMORY_USERS[clean_id]["locked_until"] = None
                    if new_pw_hash:
                        _MEMORY_USERS[clean_id]["password_hash"] = new_pw_hash
                return {
                    "id": u.id,
                    "username": u.username,
                    "email": u.email,
                    "full_name": u.full_name,
                    "role": u.role,
                    "allowed_models": u.allowed_models,
                    "default_model": u.default_model,
                    "is_active": bool(u.is_active),
                    "failed_login_attempts": u.failed_login_attempts or 0,
                }
        except HTTPException:
            raise
        except Exception:
            pass

    if clean_id not in _MEMORY_USERS:
        raise HTTPException(status_code=404, detail=f"User '{clean_id}' not found")
    mu = _MEMORY_USERS[clean_id]
    if req.full_name is not None:
        mu["full_name"] = req.full_name.strip()
    if req.email is not None:
        mu["email"] = req.email.strip().lower()
    if req.role is not None:
        mu["role"] = "admin" if req.role == "admin" else "user"
    if req.allowed_models is not None:
        mu["allowed_models"] = req.allowed_models
    if req.default_model is not None:
        mu["default_model"] = req.default_model
    if req.is_active is not None:
        mu["is_active"] = bool(req.is_active)
    if req.unlock_account:
        mu["failed_login_attempts"] = 0
        mu["locked_until"] = None
    if new_pw_hash:
        mu["password_hash"] = new_pw_hash
    return {k: v for k, v in mu.items() if k != "password_hash"}


@router.delete("/admin/users/{user_id}")
async def admin_delete_user(
    user_id: str,
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    """Delete a user account and revoke all their active sessions."""
    clean_id = user_id.strip()
    if clean_id == str(admin_user.get("id")):
        raise HTTPException(status_code=400, detail="Không thể tự xóa tài khoản Quản trị viên đang đăng nhập.")

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord, User

            with SessionLocal() as db:
                u = db.query(User).filter(User.id == clean_id).first()
                if not u:
                    raise HTTPException(status_code=404, detail=f"User '{clean_id}' not found")
                db.query(AuthSessionRecord).filter(AuthSessionRecord.user_id == clean_id).delete()
                db.delete(u)
                db.commit()
                _MEMORY_USERS.pop(clean_id, None)
                return {"deleted": True, "id": clean_id}
        except HTTPException:
            raise
        except Exception:
            pass

    if clean_id not in _MEMORY_USERS:
        raise HTTPException(status_code=404, detail=f"User '{clean_id}' not found")
    del _MEMORY_USERS[clean_id]
    for sid in list(_MEMORY_SESSIONS.keys()):
        if _MEMORY_SESSIONS[sid].get("user_id") == clean_id:
            del _MEMORY_SESSIONS[sid]
    return {"deleted": True, "id": clean_id}


@router.get("/admin/models")
async def admin_list_models(_admin: Dict[str, Any] = Depends(require_admin)):
    """List all upstream models (including disabled ones) for Admin management."""
    return {
        "upstream_url": get_upstream_base_url(),
        "models": list_all_models_sync(include_disabled=True),
    }


@router.post("/admin/models/sync")
async def admin_sync_models(_admin: Dict[str, Any] = Depends(require_admin)):
    """Live-sync models from `http://localhost:8080/v1/models` into PostgreSQL."""
    ensure_seed_data_sync()
    live_models = await fetch_live_models_from_proxy()

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import UpstreamModelConfig

            with SessionLocal() as db:
                existing_map = {m.id: m for m in db.query(UpstreamModelConfig).all()}
                for m in live_models:
                    mid = m["id"]
                    if mid in existing_map:
                        rec = existing_map[mid]
                        rec.owned_by = m.get("owned_by", rec.owned_by)
                        if not rec.description:
                            rec.description = m.get("description", "")
                    else:
                        db.add(
                            UpstreamModelConfig(
                                id=mid,
                                display_name=m["display_name"],
                                owned_by=m.get("owned_by", "anthropic"),
                                description=m.get("description", ""),
                                provider_type=m.get("provider_type", "claude"),
                                supports_thinking=bool(m.get("supports_thinking", False)),
                                supports_vision=bool(m.get("supports_vision", True)),
                                is_enabled=True,
                                sort_order=int(m.get("sort_order", 100)),
                            )
                        )
                    _MEMORY_MODELS[mid] = dict(m)
                db.commit()
        except Exception as e:
            logger.debug(f"Synced models to memory fallback: {e}")

    for m in live_models:
        _MEMORY_MODELS[m["id"]] = dict(m)

    all_models = list_all_models_sync(include_disabled=True)
    return {
        "synced_count": len(live_models),
        "total_models": len(all_models),
        "upstream_url": get_upstream_base_url(),
        "models": all_models,
    }


@router.patch("/admin/models/{model_id:path}")
async def admin_update_model(
    model_id: str,
    req: UpdateModelConfigRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Update model display name, enabled state, or capabilities in Admin Console."""
    ensure_seed_data_sync()
    clean_id = model_id.strip()

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import UpstreamModelConfig

            with SessionLocal() as db:
                rec = db.query(UpstreamModelConfig).filter(UpstreamModelConfig.id == clean_id).first()
                if not rec:
                    raise HTTPException(status_code=404, detail=f"Model '{clean_id}' not found")
                if req.display_name is not None:
                    rec.display_name = req.display_name.strip()
                if req.description is not None:
                    rec.description = req.description.strip()
                if req.supports_thinking is not None:
                    rec.supports_thinking = bool(req.supports_thinking)
                if req.supports_vision is not None:
                    rec.supports_vision = bool(req.supports_vision)
                if req.is_enabled is not None:
                    rec.is_enabled = bool(req.is_enabled)
                if req.sort_order is not None:
                    rec.sort_order = int(req.sort_order)
                db.commit()
                db.refresh(rec)
                return {
                    "id": rec.id,
                    "name": rec.display_name,
                    "display_name": rec.display_name,
                    "owned_by": rec.owned_by,
                    "description": rec.description,
                    "supports_thinking": bool(rec.supports_thinking),
                    "supports_vision": bool(rec.supports_vision),
                    "is_enabled": bool(rec.is_enabled),
                    "sort_order": rec.sort_order,
                }
        except HTTPException:
            raise
        except Exception:
            pass

    if clean_id not in _MEMORY_MODELS:
        raise HTTPException(status_code=404, detail=f"Model '{clean_id}' not found")
    m = _MEMORY_MODELS[clean_id]
    if req.display_name is not None:
        m["display_name"] = req.display_name.strip()
    if req.description is not None:
        m["description"] = req.description.strip()
    if req.supports_thinking is not None:
        m["supports_thinking"] = bool(req.supports_thinking)
    if req.supports_vision is not None:
        m["supports_vision"] = bool(req.supports_vision)
    if req.is_enabled is not None:
        m["is_enabled"] = bool(req.is_enabled)
    return {**m, "name": m["display_name"]}


@router.get("/admin/api-keys")
async def admin_list_api_keys(_admin: Dict[str, Any] = Depends(require_admin)):
    """List all API keys and their assigned model entitlements."""
    ensure_seed_data_sync()
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ApiKeyRecord

            with SessionLocal() as db:
                rows = db.query(ApiKeyRecord).order_by(ApiKeyRecord.created_at.desc()).all()
                return {
                    "api_keys": [
                        {
                            "id": r.id,
                            "user_id": r.user_id,
                            "name": r.name,
                            "key_value": r.key_value,
                            "key_prefix": r.key_prefix,
                            "role": r.role,
                            "allowed_models": r.allowed_models or ["*"],
                            "default_model": r.default_model,
                            "allowed_tools": r.allowed_tools or ["*"],
                            "is_active": bool(r.is_active),
                            "usage_count": r.usage_count or 0,
                            "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
                            "created_at": r.created_at.isoformat() if r.created_at else None,
                        }
                        for r in rows
                    ]
                }
        except Exception:
            pass
    return {"api_keys": list(_MEMORY_KEYS.values())}


@router.post("/admin/api-keys")
async def admin_create_api_key(
    req: CreateApiKeyRequest,
    admin_user: Dict[str, Any] = Depends(require_admin),
):
    """Create a new API key (hashed with SHA-256) and assign specific models from `localhost:8080`."""
    ensure_seed_data_sync()
    raw_key = (
        req.custom_key.strip()
        if req.custom_key and req.custom_key.strip()
        else f"sk-claude-{secrets.token_urlsafe(18)}"
    )
    key_hash = hash_token_sha256(raw_key)
    prefix = raw_key[:14]
    role = "admin" if req.role == "admin" else "user"
    allowed_models = req.allowed_models if req.allowed_models else ["*"]
    default_model = req.default_model or (
        allowed_models[0] if allowed_models and allowed_models[0] != "*" else "claude-sonnet-4-6"
    )

    new_id = uuid7_str()
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ApiKeyRecord

            with SessionLocal() as db:
                existing = db.query(ApiKeyRecord).filter(ApiKeyRecord.key_value == raw_key).first()
                if existing:
                    raise HTTPException(status_code=400, detail="API Key value already exists.")
                rec = ApiKeyRecord(
                    id=new_id,
                    user_id=str(admin_user["id"]),
                    name=req.name.strip(),
                    key_value=raw_key,
                    key_hash=key_hash,
                    key_prefix=prefix,
                    role=role,
                    allowed_models=allowed_models,
                    default_model=default_model,
                    allowed_tools=req.allowed_tools or ["*"],
                    is_active=True,
                    usage_count=0,
                )
                db.add(rec)
                db.commit()
                db.refresh(rec)
                _MEMORY_KEYS[raw_key] = {
                    "id": rec.id,
                    "user_id": rec.user_id,
                    "name": rec.name,
                    "key_value": rec.key_value,
                    "key_hash": key_hash,
                    "key_prefix": rec.key_prefix,
                    "role": rec.role,
                    "allowed_models": rec.allowed_models,
                    "default_model": rec.default_model,
                    "allowed_tools": rec.allowed_tools,
                    "is_active": bool(rec.is_active),
                    "usage_count": rec.usage_count,
                    "created_at": rec.created_at.isoformat() if rec.created_at else None,
                }
                return _MEMORY_KEYS[raw_key]
        except HTTPException:
            raise
        except Exception:
            pass

    item = {
        "id": new_id,
        "user_id": str(admin_user["id"]),
        "name": req.name.strip(),
        "key_value": raw_key,
        "key_hash": key_hash,
        "key_prefix": prefix,
        "role": role,
        "allowed_models": allowed_models,
        "default_model": default_model,
        "allowed_tools": req.allowed_tools or ["*"],
        "is_active": True,
        "usage_count": 0,
        "last_used_at": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _MEMORY_KEYS[raw_key] = item
    return item


@router.patch("/admin/api-keys/{key_id}")
async def admin_update_api_key(
    key_id: str,
    req: UpdateApiKeyRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Update an API key's name, role, allowed models, default model, or active status."""
    ensure_seed_data_sync()
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ApiKeyRecord

            with SessionLocal() as db:
                rec = db.query(ApiKeyRecord).filter(ApiKeyRecord.id == key_id).first()
                if not rec:
                    raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")
                if req.name is not None:
                    rec.name = req.name.strip()
                if req.role is not None:
                    rec.role = "admin" if req.role == "admin" else "user"
                if req.allowed_models is not None:
                    rec.allowed_models = req.allowed_models
                if req.default_model is not None:
                    rec.default_model = req.default_model
                if req.allowed_tools is not None:
                    rec.allowed_tools = req.allowed_tools
                if req.is_active is not None:
                    rec.is_active = bool(req.is_active)
                db.commit()
                db.refresh(rec)
                return {
                    "id": rec.id,
                    "name": rec.name,
                    "key_value": rec.key_value,
                    "key_prefix": rec.key_prefix,
                    "role": rec.role,
                    "allowed_models": rec.allowed_models,
                    "default_model": rec.default_model,
                    "allowed_tools": rec.allowed_tools,
                    "is_active": bool(rec.is_active),
                    "usage_count": rec.usage_count or 0,
                }
        except HTTPException:
            raise
        except Exception:
            pass

    for v in _MEMORY_KEYS.values():
        if v.get("id") == key_id:
            if req.name is not None:
                v["name"] = req.name.strip()
            if req.role is not None:
                v["role"] = "admin" if req.role == "admin" else "user"
            if req.allowed_models is not None:
                v["allowed_models"] = req.allowed_models
            if req.default_model is not None:
                v["default_model"] = req.default_model
            if req.allowed_tools is not None:
                v["allowed_tools"] = req.allowed_tools
            if req.is_active is not None:
                v["is_active"] = bool(req.is_active)
            return v
    raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")


@router.delete("/admin/api-keys/{key_id}")
async def admin_delete_api_key(
    key_id: str,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Delete an API key by UUIDv7 ID."""
    ensure_seed_data_sync()
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ApiKeyRecord

            with SessionLocal() as db:
                rec = db.query(ApiKeyRecord).filter(ApiKeyRecord.id == key_id).first()
                if not rec:
                    raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")
                db.delete(rec)
                db.commit()
                for k in list(_MEMORY_KEYS.keys()):
                    if _MEMORY_KEYS[k].get("id") == key_id:
                        del _MEMORY_KEYS[k]
                return {"deleted": True, "id": key_id}
        except HTTPException:
            raise
        except Exception:
            pass

    for k in list(_MEMORY_KEYS.keys()):
        if _MEMORY_KEYS[k].get("id") == key_id:
            del _MEMORY_KEYS[k]
            return {"deleted": True, "id": key_id}
    raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")


@router.get("/admin/settings")
async def admin_get_settings(_admin: Dict[str, Any] = Depends(require_admin)):
    """Return upstream proxy configuration and runtime model settings."""
    return {
        "upstream_url": get_upstream_base_url(),
        "provider": settings.llm_provider,
        "default_model": settings.llm_model,
        "temperature": settings.llm_temperature,
        "recursion_limit": settings.recursion_limit,
    }


@router.put("/admin/settings")
async def admin_update_settings(
    req: UpdateUpstreamSettingsRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Update runtime upstream proxy URL, default model, or temperature."""
    from app.agent.llm import clear_llm_cache

    if req.upstream_url is not None and req.upstream_url.strip():
        clean_url = normalize_host_url(req.upstream_url.strip())
        settings.anthropic_api_url = clean_url
        settings.openai_api_base = f"{clean_url.rstrip('/')}/v1" if not clean_url.endswith("/v1") else clean_url
        os.environ["UPSTREAM_PROXY_URL"] = clean_url
    if req.default_model is not None and req.default_model.strip():
        settings.llm_model = req.default_model.strip()
    if req.temperature is not None:
        settings.llm_temperature = float(req.temperature)

    clear_llm_cache()
    return await admin_get_settings(_admin)
