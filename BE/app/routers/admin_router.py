"""FastAPI router for Enterprise Admin Console (Users, Overview, Tools & Skills)."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import require_admin
from app.auth.security import (
    hash_password,
    validate_password_strength,
)
from app.schemas.admin import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
)
from app.services.auth_service import (
    _MEMORY_SESSIONS,
    _MEMORY_USERS,
    ensure_seed_data_sync,
    is_db_online,
    list_all_tools_sync,
)
from app.services.llm_provider_service import mask_api_key
from app.services.workspace_service import list_all_skills_sync
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.admin_router")

router = APIRouter(prefix="/api", tags=["admin"])


@router.get("/admin/overview")
async def admin_overview(_admin: Dict[str, Any] = Depends(require_admin)):
    """Return comprehensive system metrics for the Admin Console dashboard."""
    ensure_seed_data_sync()
    now = datetime.now(timezone.utc)

    total_users = len(_MEMORY_USERS)
    active_users = sum(1 for u in _MEMORY_USERS.values() if u.get("is_active", True))
    locked_users = sum(
        1
        for u in _MEMORY_USERS.values()
        if (
            u.get("locked_until")
            and (
                u["locked_until"].replace(tzinfo=timezone.utc)
                if u["locked_until"].tzinfo is None
                else u["locked_until"]
            )
            > now
        )
    )
    total_files = 0
    storage_size_bytes = 0

    if is_db_online():
        try:
            from sqlalchemy import func
            from app.database import SessionLocal
            from app.models import StorageFile, User

            with SessionLocal() as db:
                users = db.query(User).all()
                total_users = len(users)
                active_users = sum(1 for u in users if u.is_active)
                locked_users = sum(
                    1
                    for u in users
                    if u.locked_until
                    and (
                        u.locked_until.replace(tzinfo=timezone.utc)
                        if u.locked_until.tzinfo is None
                        else u.locked_until
                    )
                    > now
                )
                total_files = db.query(StorageFile).filter(StorageFile.status != "deleted").count()
                storage_size_bytes = (
                    db.query(func.coalesce(func.sum(StorageFile.file_size), 0))
                    .filter(StorageFile.status != "deleted")
                    .scalar()
                    or 0
                )
        except Exception as e:
            logger.debug(f"DB admin_overview error: {e}")

    tools = list_all_tools_sync(include_disabled=True)
    total_tools = len(tools)

    skills = list_all_skills_sync(user_id=None)
    total_skills = len(skills)

    return {
        "total_users": total_users,
        "active_users": active_users,
        "locked_users": locked_users,
        "total_files": total_files,
        "storage_size_bytes": storage_size_bytes,
        "total_tools": total_tools,
        "total_skills": total_skills,
    }


@router.get("/admin/users")
async def admin_list_users(_admin: Dict[str, Any] = Depends(require_admin)):
    """List all registered users for Admin governance."""
    ensure_seed_data_sync()
    now = datetime.now(timezone.utc)
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User, UserLLMProvider

            with SessionLocal() as db:
                rows = db.query(User).order_by(User.created_at.desc()).all()
                all_prov_records = db.query(UserLLMProvider).all()
                user_prov_map: Dict[str, List[Dict[str, Any]]] = {}
                for p_rec in all_prov_records:
                    if p_rec.user_id not in user_prov_map:
                        user_prov_map[p_rec.user_id] = []
                    user_prov_map[p_rec.user_id].append({
                        "id": p_rec.id,
                        "provider": p_rec.provider_id,
                        "host": p_rec.host,
                        "model": p_rec.selected_model,
                        "api_key_masked": mask_api_key(p_rec.api_key),
                        "has_api_key": bool(p_rec.api_key),
                        "is_active": p_rec.is_active,
                    })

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
                            "allowed_skills": r.allowed_skills or ["*"],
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
                            "llm_provider": r.llm_provider,
                            "llm_host": r.llm_host,
                            "llm_model": r.llm_model,
                            "llm_api_key_masked": mask_api_key(r.llm_api_key),
                            "has_llm_api_key": bool(r.llm_api_key),
                            "configured_providers": user_prov_map.get(r.id, []),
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
                "allowed_skills": u.get("allowed_skills") or ["*"],
                "is_active": bool(u.get("is_active", True)),
                "failed_login_attempts": u.get("failed_login_attempts") or 0,
                "is_locked": bool(isinstance(lu, datetime) and lu > now),
                "last_login_at": u.get("last_login_at"),
                "created_at": u.get("created_at"),
                "llm_provider": u.get("llm_provider"),
                "llm_host": u.get("llm_host"),
                "llm_model": u.get("llm_model"),
                "llm_api_key_masked": mask_api_key(u.get("llm_api_key")),
                "has_llm_api_key": bool(u.get("llm_api_key")),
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
    allowed_tools = req.allowed_tools if req.allowed_tools is not None else ["*"]
    allowed_skills = req.allowed_skills if req.allowed_skills is not None else ["*"]
    default_model = req.default_model or (
        allowed_models[0] if allowed_models and allowed_models[0] != "*" else "claude-sonnet-4-6"
    )
    pw_hash = hash_password(req.password)
    new_id = uuid7_str()
    now = datetime.now(timezone.utc)

    if is_db_online():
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
                    allowed_tools=allowed_tools,
                    allowed_skills=allowed_skills,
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
        "allowed_tools": allowed_tools,
        "allowed_skills": allowed_skills,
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

    if is_db_online():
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
                if req.allowed_skills is not None:
                    u.allowed_skills = req.allowed_skills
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
                            "allowed_tools": u.allowed_tools,
                            "allowed_skills": u.allowed_skills,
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
        raise HTTPException(
            status_code=400,
            detail="Không thể tự xóa tài khoản Quản trị viên đang đăng nhập.",
        )

    if is_db_online():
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


@router.get("/admin/users/{user_id}/providers")
@router.get("/admin/users/{user_id}/api-key")
async def admin_get_user_api_key(
    user_id: str,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Retrieve unmasked LLM API keys and all configured providers for a specific user (Admin monitoring only)."""
    ensure_seed_data_sync()
    clean_id = user_id.strip()
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User, UserLLMProvider

            with SessionLocal() as db:
                u = db.query(User).filter(User.id == clean_id).first()
                if not u:
                    raise HTTPException(status_code=404, detail="Người dùng không tồn tại.")

                p_records = db.query(UserLLMProvider).filter(UserLLMProvider.user_id == clean_id).all()
                prov_list = [
                    {
                        "id": p.id,
                        "provider": p.provider_id,
                        "host": p.host,
                        "api_key": p.api_key or "",
                        "model": p.selected_model,
                        "is_active": p.is_active,
                        "models_cache": p.models_cache or [],
                    }
                    for p in p_records
                ]

                return {
                    "user_id": u.id,
                    "username": u.username,
                    "provider": u.llm_provider,
                    "host": u.llm_host,
                    "api_key": u.llm_api_key or "",
                    "model": u.llm_model,
                    "providers": prov_list,
                }
        except HTTPException:
            raise
        except Exception:
            pass

    u_mem = _MEMORY_USERS.get(clean_id)
    if not u_mem:
        raise HTTPException(status_code=404, detail="Người dùng không tồn tại.")
    cur_configs = u_mem.get("llm_configs") or {}
    mem_provs = []
    for pk, pdata in cur_configs.items():
        mem_provs.append({
            "provider": pk,
            "host": pdata.get("host"),
            "api_key": pdata.get("api_key") or "",
            "model": pdata.get("model"),
            "is_active": (pk == u_mem.get("llm_provider")),
        })
    return {
        "user_id": u_mem["id"],
        "username": u_mem["username"],
        "provider": u_mem.get("llm_provider"),
        "host": u_mem.get("llm_host"),
        "api_key": u_mem.get("llm_api_key") or "",
        "model": u_mem.get("llm_model"),
        "providers": mem_provs,
    }


@router.get("/admin/tools")
async def admin_list_tools(_admin: Dict[str, Any] = Depends(require_admin)):
    """List all available tools in the system from PostgreSQL."""
    return {"tools": list_all_tools_sync(include_disabled=True)}


@router.patch("/admin/tools/{tool_id}")
async def admin_update_tool(
    tool_id: str,
    payload: Dict[str, Any],
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Enable or disable a tool globally."""
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import SystemTool

            with SessionLocal() as db:
                rec = db.query(SystemTool).filter(SystemTool.id == tool_id).first()
                if not rec:
                    raise HTTPException(status_code=404, detail=f"Tool '{tool_id}' not found.")
                if "is_enabled" in payload:
                    rec.is_enabled = bool(payload["is_enabled"])
                db.commit()
                db.refresh(rec)
                return {"id": rec.id, "name": rec.name, "is_enabled": rec.is_enabled}
        except HTTPException:
            raise
        except Exception as e:
            logger.debug(f"Tool update error: {e}")
    return {"id": tool_id, "is_enabled": payload.get("is_enabled", True)}


@router.get("/admin/skills")
async def admin_list_skills(_admin: Dict[str, Any] = Depends(require_admin)):
    """List all system skills for Admin permission assignment."""
    return {"skills": list_all_skills_sync(user_id=None)}
