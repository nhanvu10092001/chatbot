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
from app.const import (
    DEFAULT_SEED_KEYS,
    DEFAULT_SEED_USERS,
    DEFAULT_UPSTREAM_MODELS,
)
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.services.auth_service")

_MEMORY_MODELS: Dict[str, Dict[str, Any]] = {}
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
            "allowed_skills": list(u.get("allowed_skills") or ["*"]),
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
    if description and "->" not in description and description != model_id:
        return description
    return model_id.replace("-", " ").title()


def _infer_supports_thinking(model_id: str, description: str) -> bool:
    combined = f"{model_id} {description}".lower()
    return any(
        kw in combined
        for kw in ("thinking", "opus", "sonnet", "flash-high", "pro-high", "reason")
    )


def list_all_tools_sync(include_disabled: bool = False) -> List[Dict[str, Any]]:
    """Return all system tools from PostgreSQL `system_tools` or memory fallback."""
    ensure_seed_data_sync()
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import SystemTool

            with SessionLocal() as db:
                query = db.query(SystemTool)
                if not include_disabled:
                    query = query.filter(SystemTool.is_enabled == True)
                tools = query.order_by(SystemTool.category.asc(), SystemTool.name.asc()).all()
                if tools:
                    return [
                        {
                            "id": t.id,
                            "name": t.id,
                            "label": t.name,
                            "category": t.category,
                            "category_label": t.category_label,
                            "description": t.description or "",
                            "is_enabled": t.is_enabled,
                        }
                        for t in tools
                    ]
        except Exception as e:
            logger.debug(f"DB list_all_tools_sync fallback: {e}")

    # Fallback to in-memory TOOLS_CATALOG
    from app.agent.tools.catalog import TOOLS_CATALOG
    result = []
    for item in TOOLS_CATALOG:
        if not include_disabled and not item.get("default_enabled", True):
            continue
        result.append(
            {
                "id": item["name"],
                "name": item["name"],
                "label": item["label"],
                "category": item.get("category", "utilities"),
                "category_label": item.get("category_label", "Utilities"),
                "description": item.get("description", ""),
                "is_enabled": item.get("default_enabled", True),
            }
        )
    return result


async def fetch_live_models_from_proxy() -> List[Dict[str, Any]]:
    """Fetch live models from `http://host.docker.internal:8080/v1/models` or local proxy.

    STRICT NO-FALLBACK RULE:
    Returns ONLY live models directly retrieved from the proxy.
    If proxy is unreachable or returns no models, returns an empty list [] - NEVER falls back.
    """
    base_url = get_upstream_base_url()
    candidate_urls = [
        f"{base_url}/v1/models",
        f"{base_url}/models",
        "http://host.docker.internal:8080/v1/models",
        "http://host.docker.internal:8080/models",
        "http://localhost:8080/v1/models",
        "http://localhost:8080/models",
    ]
    seen = set()
    urls = []
    for u in candidate_urls:
        if u not in seen:
            seen.add(u)
            urls.append(u)

    headers: Dict[str, str] = {}
    current_key = (
        os.getenv("UPSTREAM_API_KEY")
        or getattr(settings, "anthropic_api_key", "")
        or getattr(settings, "openai_api_key", "")
        or os.getenv("ANTHROPIC_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or ""
    )
    if current_key and current_key.strip() and current_key.strip() != "test":
        headers["Authorization"] = f"Bearer {current_key.strip()}"

    async with httpx.AsyncClient(timeout=4.0) as client:
        for url in urls:
            try:
                resp = await client.get(url, headers=headers)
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

    # STRICT NO FALLBACK: return empty list if proxy unavailable
    return []


async def sync_live_models_to_db() -> Dict[str, Any]:
    """Live-sync models from upstream proxy into PostgreSQL and memory cache.

    STRICT NO-FALLBACK RULE:
    - If proxy check fails or returns no models, returns status: 'fail' immediately.
    - Never falls back to preset or fake models.
    - Prunes any models from DB that are no longer present in upstream proxy.
    """
    live_models = await fetch_live_models_from_proxy()
    if not live_models:
        return {
            "status": "fail",
            "message": "Không tìm thấy model nào từ upstream proxy (:8080). Không thực hiện fallback.",
            "synced_count": 0,
            "total_models": len(list_all_models_sync(include_disabled=True)),
            "upstream_url": get_upstream_base_url(),
            "models": list_all_models_sync(include_disabled=True),
        }

    live_ids = {m["id"] for m in live_models}

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import UpstreamModelConfig

            with SessionLocal() as db:
                # 1. Prune models from DB that do not exist upstream (removes all fake fallback models)
                db.query(UpstreamModelConfig).filter(~UpstreamModelConfig.id.in_(live_ids)).delete(synchronize_session=False)

                # 2. Add or update live models
                existing_map = {m.id: m for m in db.query(UpstreamModelConfig).all()}
                for m in live_models:
                    mid = m["id"]
                    if mid in existing_map:
                        rec = existing_map[mid]
                        rec.display_name = m.get("display_name", rec.display_name)
                        rec.owned_by = m.get("owned_by", rec.owned_by)
                        rec.description = m.get("description", rec.description)
                        rec.sort_order = int(m.get("sort_order", 100))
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
                db.commit()
        except Exception as e:
            logger.error(f"Error syncing live models to DB: {e}")

    # Synchronize in-memory cache strictly with live models
    _MEMORY_MODELS.clear()
    for m in live_models:
        _MEMORY_MODELS[m["id"]] = dict(m)

    all_models = list_all_models_sync(include_disabled=True)
    return {
        "status": "success",
        "synced_count": len(live_models),
        "total_models": len(all_models),
        "upstream_url": get_upstream_base_url(),
        "models": all_models,
    }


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
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS allowed_skills JSONB DEFAULT '[\"*\"]'::jsonb",
            "ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS allowed_skills JSONB DEFAULT '[\"*\"]'::jsonb",
        ]
        with engine.begin() as conn:
            for stmt in alter_statements:
                try:
                    conn.execute(text(stmt))
                except Exception:
                    pass

        with SessionLocal() as db:
            try:
                known_fake_ids = {
                    "gemini-4-argon-high",
                    "gemini-4-argon-medium",
                    "gemini-4-argon-low",
                    "gemini-3.1-pro-high",
                    "claude-opus-4-7",
                    "claude-opus-4-8",
                    "claude-opus-4-6",
                    "claude-haiku-1",
                    "claude-haiku-2",
                    "claude-haiku-3",
                    "Fable 5 argon",
                    "Opus 5 - 3.8 flash",
                }
                db.query(UpstreamModelConfig).filter(UpstreamModelConfig.id.in_(known_fake_ids)).delete(synchronize_session=False)
                db.commit()
            except Exception as me:
                db.rollback()
                logger.debug(f"Model purge warning: {me}")

            try:
                from app.agent.tools.catalog import TOOLS_CATALOG
                from app.models import SystemTool

                existing_tools = {t.id for t in db.query(SystemTool.id).all()}
                for item in TOOLS_CATALOG:
                    tid = item["name"]
                    if tid not in existing_tools:
                        db.add(
                            SystemTool(
                                id=tid,
                                name=item["label"],
                                category=item.get("category", "utilities"),
                                category_label=item.get("category_label", "Utilities"),
                                description=item.get("description", ""),
                                is_enabled=item.get("default_enabled", True),
                            )
                        )
                db.commit()
            except Exception as te:
                db.rollback()
                logger.debug(f"Tools seeding warning: {te}")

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
        resolved_default = filtered_models[0]["id"] if filtered_models else ""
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
        "allowed_skills": user_dict.get("allowed_skills") or ["*"],
        "has_llm_configured": bool(user_dict.get("llm_provider") and user_dict.get("llm_model")),
        "llm_provider": user_dict.get("llm_provider") or "",
        "llm_host": user_dict.get("llm_host") or "",
        "llm_model": user_dict.get("llm_model") or "",
        "models": user_dict.get("llm_models_cache") or (
            [{"id": user_dict["llm_model"], "name": user_dict["llm_model"]}]
            if user_dict.get("llm_model")
            else []
        ),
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
                        "default_model": u.llm_model or u.default_model or "",
                        "allowed_tools": u.allowed_tools or ["*"],
                        "allowed_skills": u.allowed_skills or ["*"],
                        "is_active": bool(u.is_active),
                        "llm_provider": u.llm_provider,
                        "llm_host": u.llm_host,
                        "llm_api_key": u.llm_api_key,
                        "llm_model": u.llm_model,
                        "llm_models_cache": u.llm_models_cache or [],
                        "llm_configs": u.llm_configs or {},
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
