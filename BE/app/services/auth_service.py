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
    DEFAULT_SEED_USERS,
)
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.services.auth_service")

_MEMORY_USERS: Dict[str, Dict[str, Any]] = {}
_MEMORY_SESSIONS: Dict[str, Dict[str, Any]] = {}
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


def ensure_seed_data_sync() -> None:
    """Ensure tables, tenant columns, default models, users, and API keys exist in PostgreSQL."""
    global _SEEDED
    _init_memory_seeds()
    if _SEEDED or not is_db_online():
        return
    try:
        from sqlalchemy import or_, text
        from app.database import Base, SessionLocal, engine
        from app.models import User

        Base.metadata.create_all(bind=engine)

        alter_statements = [
            "ALTER TABLE files ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE user_memories ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE daily_tasks ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE projects ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE custom_skills ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS allowed_skills JSONB DEFAULT '[\"*\"]'::jsonb",
        ]
        with engine.begin() as conn:
            for stmt in alter_statements:
                try:
                    conn.execute(text(stmt))
                except Exception:
                    pass

        with SessionLocal() as db:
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
                        existing_u.password_hash = hash_password(u["raw_password"])
                db.commit()
            except Exception as ue:
                db.rollback()
                logger.debug(f"User seeding warning: {ue}")

            _SEEDED = True
    except Exception as e:
        logger.debug(f"DB seeding skipped (using in-memory fallback): {e}")


def _build_auth_profile_dict(
    user_dict: Dict[str, Any],
    access_token: Optional[str] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    allowed_list = user_dict.get("allowed_models") or ["*"]
    role = user_dict.get("role") or "user"
    # Prioritize user's actual configured LLM model over any legacy default_model
    default_m = user_dict.get("llm_model") or user_dict.get("default_model") or ""
    display_name = (
        user_dict.get("full_name")
        or user_dict.get("name")
        or user_dict.get("username")
        or "Workspace User"
    )
    raw_models = user_dict.get("llm_models_cache") or (
        [{"id": user_dict["llm_model"], "name": user_dict["llm_model"]}]
        if user_dict.get("llm_model")
        else []
    )
    user_models = []
    for rm in raw_models:
        if isinstance(rm, dict):
            m_id = str(rm.get("id") or rm.get("name") or "")
            m_name = str(rm.get("name") or rm.get("display_name") or m_id)
            m_disp = str(rm.get("display_name") or m_name or m_id)
            user_models.append({
                **rm,
                "id": m_id,
                "name": m_name,
                "display_name": m_disp,
            })
        elif isinstance(rm, str) and rm.strip():
            user_models.append({
                "id": rm.strip(),
                "name": rm.strip(),
                "display_name": rm.strip(),
            })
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
        "models": user_models,
    }
    if access_token:
        payload["access_token"] = access_token
        payload["token_type"] = "bearer"
        payload["expires_in"] = ACCESS_TOKEN_TTL_SECONDS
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
        except Exception:
            pass
    if clean_id in _MEMORY_USERS:
        return _MEMORY_USERS[clean_id]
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
    """Validate a Bearer JWT Access Token."""
    ensure_seed_data_sync()
    clean = (credential or "").strip()
    if clean.lower().startswith("bearer "):
        clean = clean[7:].strip()

    if not clean:
        return {
            "valid": False,
            "error": "Yêu cầu đăng nhập. Vui lòng đăng nhập để tiếp tục.",
        }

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
                "default_model": "",
                "allowed_tools": ["*"],
                "allowed_skills": ["*"],
                "is_active": True,
            }
        if not user_obj.get("is_active", True):
            return {"valid": False, "error": "Tài khoản của bạn đã bị khóa bởi Quản trị viên."}
        return _build_auth_profile_dict(
            user_obj,
            access_token=clean,
            session_id=sid or None,
        )
    except ValueError as e:
        return {"valid": False, "error": str(e)}


verify_jwt_token = verify_token_or_api_key


def resolve_user_from_refresh_cookie(raw_refresh_token: str) -> Optional[Dict[str, Any]]:
    """Resolve user profile from an active (unrevoked, unexpired) refresh token cookie."""
    clean_rt = (raw_refresh_token or "").strip()
    if not clean_rt:
        return None
    rt_hash = hash_token_sha256(clean_rt)
    now = datetime.now(timezone.utc)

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
                            return _build_auth_profile_dict(u, session_id=sess.id)
        except Exception:
            pass

    for sess in _MEMORY_SESSIONS.values():
        if sess.get("refresh_token_hash") == rt_hash and not sess.get("is_revoked", False):
            exp = sess.get("expires_at")
            if isinstance(exp, datetime) and exp > now:
                u = _MEMORY_USERS.get(sess["user_id"])
                if u and u.get("is_active", True):
                    return _build_auth_profile_dict(u, session_id=sess["id"])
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
