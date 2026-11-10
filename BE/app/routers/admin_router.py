"""FastAPI router for Enterprise Admin Console (Users, API Keys, Upstream Models, Proxy Settings & Overview)."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
import re
import secrets
from typing import Any, Dict, Optional, Tuple
import httpx

from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import require_admin
from app.auth.security import (
    hash_password,
    hash_token_sha256,
    validate_password_strength,
)
from app.config import normalize_host_url, settings
from app.schemas.admin import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    CreateApiKeyRequest,
    UpdateApiKeyRequest,
    UpdateModelConfigRequest,
    UpdateUpstreamSettingsRequest,
)
from app.services.auth_service import (
    _MEMORY_KEYS,
    _MEMORY_MODELS,
    _MEMORY_SESSIONS,
    _MEMORY_USERS,
    ensure_seed_data_sync,
    fetch_live_models_from_proxy,
    get_upstream_base_url,
    is_db_online,
    list_all_models_sync,
)
from app.services.llm_provider_service import mask_api_key
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.admin_router")

router = APIRouter(prefix="/api", tags=["admin"])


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

    if is_db_online():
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

    has_key, masked_key = _get_current_api_key_status()

    return {
        "upstream_url": get_upstream_base_url(),
        "default_model": settings.llm_model,
        "has_api_key": has_key,
        "api_key_masked": masked_key,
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
    from app.services.auth_service import list_all_tools_sync
    return {"tools": list_all_tools_sync(include_disabled=True)}


@router.patch("/admin/tools/{tool_id}")
async def admin_update_tool(
    tool_id: str,
    payload: Dict[str, Any],
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Enable or disable a tool globally."""
    from app.services.auth_service import is_db_online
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
    from app.services.workspace_service import list_all_skills_sync
    return {"skills": list_all_skills_sync(user_id=None)}


@router.get("/admin/models")
async def admin_list_models(_admin: Dict[str, Any] = Depends(require_admin)):
    """List all upstream models (including disabled ones) for Admin management."""
    return {
        "upstream_url": get_upstream_base_url(),
        "models": list_all_models_sync(include_disabled=True),
    }


@router.post("/admin/models/sync")
async def admin_sync_models(_admin: Dict[str, Any] = Depends(require_admin)):
    """Live-sync models from `http://host.docker.internal:8080/v1/models` into PostgreSQL."""
    ensure_seed_data_sync()
    live_models = await fetch_live_models_from_proxy()

    if is_db_online():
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

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import UpstreamModelConfig

            with SessionLocal() as db:
                rec = (
                    db.query(UpstreamModelConfig)
                    .filter(UpstreamModelConfig.id == clean_id)
                    .first()
                )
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
    if is_db_online():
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
    """Create a new API key (hashed with SHA-256) and assign specific models."""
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
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ApiKeyRecord

            with SessionLocal() as db:
                existing = (
                    db.query(ApiKeyRecord).filter(ApiKeyRecord.key_value == raw_key).first()
                )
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
    if is_db_online():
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
    if is_db_online():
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


def _get_current_api_key_status() -> Tuple[bool, str]:
    current_key = (
        os.getenv("UPSTREAM_API_KEY")
        or getattr(settings, "anthropic_api_key", "")
        or getattr(settings, "openai_api_key", "")
        or os.getenv("ANTHROPIC_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or ""
    ).strip()
    has_key = bool(current_key and current_key != "test")
    masked_key = ""
    if has_key:
        if len(current_key) <= 8:
            masked_key = "••••••••"
        else:
            masked_key = f"{current_key[:4]}••••••••{current_key[-4:]}"
    return has_key, masked_key


@router.get("/admin/settings")
async def admin_get_settings(_admin: Dict[str, Any] = Depends(require_admin)):
    """Return upstream proxy configuration and runtime model settings."""
    has_key, masked_key = _get_current_api_key_status()
    return {
        "upstream_url": get_upstream_base_url(),
        "provider": settings.llm_provider,
        "default_model": settings.llm_model,
        "temperature": settings.llm_temperature,
        "recursion_limit": settings.recursion_limit,
        "has_api_key": has_key,
        "api_key_masked": masked_key,
    }


@router.put("/admin/settings")
async def admin_update_settings(
    req: UpdateUpstreamSettingsRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Update runtime upstream proxy URL, provider, default model, temperature, or API key."""
    from app.agent.llm import clear_llm_cache

    if req.upstream_url is not None and req.upstream_url.strip():
        clean_url = normalize_host_url(req.upstream_url.strip())
        settings.anthropic_api_url = clean_url
        settings.openai_api_base = (
            f"{clean_url.rstrip('/')}/v1" if not clean_url.endswith("/v1") else clean_url
        )
        os.environ["UPSTREAM_PROXY_URL"] = clean_url

    if req.provider is not None and req.provider.strip():
        p = req.provider.strip().lower()
        if p in ("claude", "openai"):
            settings.llm_provider = p
            os.environ["LLM_PROVIDER"] = p

    if req.default_model is not None and req.default_model.strip():
        settings.llm_model = req.default_model.strip()
        os.environ["LLM_MODEL"] = req.default_model.strip()

    if req.temperature is not None:
        settings.llm_temperature = float(req.temperature)
        os.environ["LLM_TEMPERATURE"] = str(req.temperature)

    if req.clear_api_key:
        settings.anthropic_api_key = ""
        settings.openai_api_key = ""
        os.environ["UPSTREAM_API_KEY"] = ""
        os.environ["ANTHROPIC_API_KEY"] = ""
        os.environ["OPENAI_API_KEY"] = ""
    elif req.api_key is not None and req.api_key.strip():
        clean_key = req.api_key.strip()
        settings.anthropic_api_key = clean_key
        settings.openai_api_key = clean_key
        os.environ["UPSTREAM_API_KEY"] = clean_key
        os.environ["ANTHROPIC_API_KEY"] = clean_key
        os.environ["OPENAI_API_KEY"] = clean_key

    clear_llm_cache()
    return await admin_get_settings(_admin)


@router.post("/admin/settings/test")
async def admin_test_upstream_connection(
    req: UpdateUpstreamSettingsRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    """Test connectivity to upstream proxy and validate API key by querying models endpoint."""
    raw_url = req.upstream_url.strip() if req.upstream_url and req.upstream_url.strip() else get_upstream_base_url()
    target_url = normalize_host_url(raw_url).rstrip("/")

    target_key = (
        req.api_key.strip()
        if req.api_key is not None and req.api_key.strip()
        else (
            os.getenv("UPSTREAM_API_KEY")
            or getattr(settings, "anthropic_api_key", "")
            or getattr(settings, "openai_api_key", "")
            or os.getenv("ANTHROPIC_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or ""
        ).strip()
    )
    if req.clear_api_key:
        target_key = ""

    headers: Dict[str, str] = {}
    if target_key and target_key != "test":
        headers["Authorization"] = f"Bearer {target_key}"

    candidate_urls = [
        f"{target_url}/v1/models",
        f"{target_url}/models",
    ]
    seen = set()
    urls = []
    for u in candidate_urls:
        if u not in seen:
            seen.add(u)
            urls.append(u)

    async with httpx.AsyncClient(timeout=5.0) as client:
        last_error = None
        for url in urls:
            try:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    payload = resp.json()
                    raw_list = payload.get("data", []) if isinstance(payload, dict) else []
                    model_count = len(raw_list) if isinstance(raw_list, list) else 0
                    return {
                        "ok": True,
                        "status_code": 200,
                        "message": f"Kết nối thành công! Đã phát hiện {model_count} models từ {url}.",
                        "url": url,
                        "model_count": model_count,
                    }
                else:
                    last_error = f"HTTP {resp.status_code}: {resp.text[:150]}"
            except Exception as e:
                last_error = str(e)
        return {
            "ok": False,
            "message": f"Không thể kết nối tới upstream proxy ({last_error or 'Lỗi không xác định'}).",
        }
