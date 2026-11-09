"""Zero-Trust Authentication, RBAC Entitlements, Session Rotation, and Upstream Model Discovery Service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import os
from typing import Any, Dict, List, Optional

from fastapi import Request, Response
import httpx

from app.auth.security import (
    ACCESS_TOKEN_TTL_SECONDS,
    REFRESH_COOKIE_NAME,
    REFRESH_TOKEN_TTL_DAYS,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token_sha256,
)
from app.config import normalize_host_url, settings
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.services.auth_service")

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

_MEMORY_MODELS: Dict[str, Dict[str, Any]] = {m["id"]: dict(m) for m in DEFAULT_UPSTREAM_MODELS}
_MEMORY_USERS: Dict[str, Dict[str, Any]] = {}
_MEMORY_SESSIONS: Dict[str, Dict[str, Any]] = {}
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


def is_db_online() -> bool:
    """Check whether PostgreSQL is reachable."""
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


_is_db_online = is_db_online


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
    if _SEEDED or not is_db_online():
        return
    try:
        from sqlalchemy import or_, text
        from app.database import Base, SessionLocal, engine
        from app.models import ApiKeyRecord, UpstreamModelConfig, User

        Base.metadata.create_all(bind=engine)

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

        with SessionLocal() as db:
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
                db.commit()
            except Exception as me:
                db.rollback()
                logger.debug(f"Model seeding warning: {me}")

            try:
                for u in DEFAULT_SEED_USERS:
                    uname = u["username"].lower()
                    uemail = u["email"].lower()
                    uid = u["id"]
                    existing_u = (
                        db.query(User)
                        .filter(or_(User.id == uid, User.username == uname, User.email == uemail))
                        .first()
                    )
                    if not existing_u:
                        db.add(
                            User(
                                id=uid,
                                username=uname,
                                email=uemail,
                                full_name=u["full_name"],
                                password_hash=hash_password(u["raw_password"]),
                                role=u["role"],
                                allowed_models=u["allowed_models"],
                                default_model=u["default_model"],
                                allowed_tools=u["allowed_tools"],
                                is_active=u["is_active"],
                                failed_login_attempts=0,
                                locked_until=None,
                            )
                        )
                    else:
                        existing_u.failed_login_attempts = 0
                        existing_u.locked_until = None
                        existing_u.is_active = True
                db.commit()
            except Exception as ue:
                db.rollback()
                logger.debug(f"User seeding warning: {ue}")

            try:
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
            except Exception as ke:
                db.rollback()
                logger.debug(f"API Key seeding warning: {ke}")

            _SEEDED = True
    except Exception as e:
        logger.debug(f"DB seeding skipped (using in-memory fallback): {e}")


def list_all_models_sync(include_disabled: bool = False) -> List[Dict[str, Any]]:
    """Return all upstream models ordered by sort_order."""
    ensure_seed_data_sync()
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import UpstreamModelConfig

            with SessionLocal() as db:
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
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ApiKeyRecord, User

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
                ak = (
                    db.query(ApiKeyRecord)
                    .filter((ApiKeyRecord.id == clean_id) | (ApiKeyRecord.user_id == clean_id))
                    .first()
                )
                if ak:
                    return {
                        "id": ak.user_id or ak.id,
                        "username": ak.name.lower().replace(" ", "_"),
                        "email": "",
                        "full_name": ak.name,
                        "role": ak.role,
                        "allowed_models": ak.allowed_models or ["*"],
                        "default_model": ak.default_model,
                        "allowed_tools": ak.allowed_tools or ["*"],
                        "is_active": bool(ak.is_active),
                    }
        except Exception:
            pass
    if clean_id in _MEMORY_USERS:
        return _MEMORY_USERS[clean_id]
    for ak_mem in _MEMORY_KEYS.values():
        if ak_mem.get("id") == clean_id or ak_mem.get("user_id") == clean_id:
            return {
                "id": ak_mem.get("user_id") or ak_mem["id"],
                "username": ak_mem["name"].lower().replace(" ", "_"),
                "email": "",
                "full_name": ak_mem["name"],
                "role": ak_mem.get("role", "user"),
                "allowed_models": ak_mem.get("allowed_models") or ["*"],
                "default_model": ak_mem.get("default_model"),
                "allowed_tools": ak_mem.get("allowed_tools") or ["*"],
                "is_active": bool(ak_mem.get("is_active", True)),
            }
    return None


def _is_session_revoked_sync(session_id: Optional[str]) -> bool:
    if not session_id:
        return False
    now = datetime.now(timezone.utc)
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import AuthSessionRecord

            with SessionLocal() as db:
                rec = db.query(AuthSessionRecord).filter(AuthSessionRecord.id == session_id).first()
                if rec:
                    if rec.is_revoked:
                        return True
                    exp = rec.expires_at
                    if exp is not None:
                        if exp.tzinfo is None:
                            exp = exp.replace(tzinfo=timezone.utc)
                        if exp <= now:
                            return True
                    return False
        except Exception:
            pass
    mem_sess = _MEMORY_SESSIONS.get(session_id)
    if mem_sess:
        if mem_sess.get("is_revoked", False):
            return True
        exp = mem_sess.get("expires_at")
        if isinstance(exp, datetime):
            exp_utc = exp.replace(tzinfo=timezone.utc) if exp.tzinfo is None else exp
            if exp_utc <= now:
                return True
        return False
    return False


def verify_token_or_api_key(
    credential: Optional[str],
    increment_usage: bool = False,
) -> Dict[str, Any]:
    """Validate either a Bearer JWT Access Token OR a Personal/Enterprise API Key (`sk-claude-...`)."""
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

    # Path A: JWT Access Token
    if clean.count(".") == 2 and not clean.startswith("sk-"):
        try:
            claims = decode_access_token(clean)
            user_id = str(claims.get("sub") or "")
            sid = str(claims.get("sid") or "")
            if sid and _is_session_revoked_sync(sid):
                return {"valid": False, "error": "Phiên đăng nhập đã bị thu hồi. Vui lòng đăng nhập lại."}
            user_obj = _get_user_by_id_sync(user_id)
            if not user_obj:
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
    if is_db_online():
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
    """Resolve user profile from an active (unrevoked, unexpired) refresh token cookie."""
    clean_rt = (raw_refresh_token or "").strip()
    if not clean_rt:
        return None
    rt_hash = hash_token_sha256(clean_rt)
    now = datetime.now(timezone.utc)
    all_enabled_models = list_all_models_sync(include_disabled=False)

    if is_db_online():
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
    remember_me: bool = True,
) -> tuple[str, str]:
    """Create a new AuthSessionRecord, set the HttpOnly refresh cookie, and return `(access_token, session_id)`."""
    session_id = uuid7_str()
    family_id = token_family_id or uuid7_str()
    raw_rt, rt_hash = generate_refresh_token()
    now = datetime.now(timezone.utc)
    ttl_days = REFRESH_TOKEN_TTL_DAYS if remember_me else 1
    expires_at = now + timedelta(days=ttl_days)
    ua = (request.headers.get("user-agent") or "")[:500] if request else ""
    ip = (request.client.host if (request and request.client) else "")[:64]

    if is_db_online():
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
        "remember_me": remember_me,
    }

    access_token, _ = create_access_token(user_dict, session_id=session_id)

    is_secure = os.getenv("COOKIE_SECURE", "false").lower() == "true"
    cookie_kwargs: Dict[str, Any] = {
        "key": REFRESH_COOKIE_NAME,
        "value": raw_rt,
        "httponly": True,
        "secure": is_secure,
        "samesite": "lax",
        "path": "/",
    }
    if remember_me:
        cookie_kwargs["max_age"] = REFRESH_TOKEN_TTL_DAYS * 86400
    response.set_cookie(**cookie_kwargs)
    return access_token, session_id


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/")
