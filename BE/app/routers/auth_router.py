"""FastAPI router for Zero-Trust Authentication (Argon2id + JWT + Rotating HttpOnly Refresh Cookie)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import re
from typing import Any, Dict, Optional

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response

from app.auth.dependencies import get_current_user
from app.auth.security import (
    ACCOUNT_LOCKOUT_MINUTES,
    MAX_FAILED_LOGIN_ATTEMPTS,
    REFRESH_COOKIE_NAME,
    decode_access_token,
    hash_password,
    hash_token_sha256,
    validate_password_strength,
    verify_password,
)
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from app.services.auth_service import (
    _MEMORY_SESSIONS,
    _MEMORY_USERS,
    _build_auth_profile_dict,
    _clear_refresh_cookie,
    _create_session_and_set_cookie,
    _get_user_by_id_sync,
    ensure_seed_data_sync,
    is_db_online,
    list_all_models_sync,
    verify_token_or_api_key,
)
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.auth_router")

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/register")
async def register_user(
    req: RegisterRequest,
    request: Request,
    response: Response,
):
    """Self-register a new User account with Argon2id password hashing and automatic session creation."""
    ensure_seed_data_sync()

    clean_email = (req.email or "").strip().lower()
    raw_username = (req.username or "").strip().lower()
    if not raw_username and "@" in clean_email:
        raw_username = clean_email.split("@")[0]
    clean_username = re.sub(r"[^a-z0-9_.\-]", "", raw_username)
    clean_name = (req.full_name or "").strip() or clean_username

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        raise HTTPException(status_code=400, detail="Địa chỉ Email không hợp lệ.")
    if len(clean_username) < 2:
        raise HTTPException(
            status_code=400,
            detail="Username phải có ít nhất 2 ký tự (chỉ gồm chữ thường, số, dấu chấm, gạch dưới hoặc gạch ngang).",
        )

    pw_err = validate_password_strength(req.password or "")
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    pw_hash = hash_password(req.password or "")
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

    if is_db_online():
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

    raw_ident = (req.identifier or req.username or req.email or "").strip()
    ident = raw_ident.lower()
    raw_pw = (req.password or "").strip()

    if not req.api_key:
        if raw_ident.startswith("sk-"):
            req.api_key = raw_ident
            ident = ""
            req.password = None
        elif raw_pw.startswith("sk-claude-"):
            req.api_key = raw_pw
            ident = ""
            req.password = None

    if ident or req.password is not None:
        if not ident or not req.password:
            raise HTTPException(
                status_code=400,
                detail="Vui lòng nhập đầy đủ tài khoản (Email/Username) và mật khẩu.",
            )

        now = datetime.now(timezone.utc)

        if is_db_online():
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
                            raise HTTPException(
                                status_code=403,
                                detail="Tài khoản của bạn đã bị khóa bởi Quản trị viên.",
                            )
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
                            raise HTTPException(
                                status_code=401,
                                detail="Tài khoản hoặc mật khẩu không chính xác.",
                            )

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
                        access_token, session_id = _create_session_and_set_cookie(
                            response, request, user_dict
                        )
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

        target_mem: Optional[Dict[str, Any]] = None
        for mu in _MEMORY_USERS.values():
            if mu["username"].lower() == ident or mu["email"].lower() == ident:
                target_mem = mu
                break

        if not target_mem:
            raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không chính xác.")

        if not target_mem.get("is_active", True):
            raise HTTPException(
                status_code=403,
                detail="Tài khoản của bạn đã bị khóa bởi Quản trị viên.",
            )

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

    if not req.api_key or not req.api_key.strip():
        raise HTTPException(
            status_code=400,
            detail="Vui lòng nhập tài khoản/mật khẩu hoặc API Key để đăng nhập.",
        )

    res = verify_token_or_api_key(req.api_key.strip(), increment_usage=False)
    if not res.get("valid"):
        raise HTTPException(status_code=401, detail=res.get("error", "API Key không hợp lệ."))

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
        raise HTTPException(
            status_code=401,
            detail="Không tìm thấy phiên đăng nhập (Refresh Token). Vui lòng đăng nhập lại.",
        )

    rt_hash = hash_token_sha256(raw_token)
    now = datetime.now(timezone.utc)
    all_enabled_models = list_all_models_sync(include_disabled=False)

    if is_db_online():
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
                        raise HTTPException(
                            status_code=401,
                            detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
                        )

                    user_obj = _get_user_by_id_sync(sess.user_id)
                    if not user_obj or not user_obj.get("is_active", True):
                        sess.is_revoked = True
                        db.commit()
                        _clear_refresh_cookie(response)
                        raise HTTPException(
                            status_code=401,
                            detail="Tài khoản không khả dụng hoặc đã bị khóa.",
                        )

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

    user_obj = _MEMORY_USERS.get(matched_sess["user_id"]) or _get_user_by_id_sync(
        matched_sess["user_id"]
    )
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
        if is_db_online():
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
                if is_db_online():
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
    if is_db_online():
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

    if is_db_online():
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
                            "ip_address": r.ip_address or "unknown",
                            "created_at": r.created_at.isoformat() if r.created_at else None,
                            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                            "is_current": r.id == current_sid,
                        }
                        for r in rows
                        if (
                            r.expires_at.replace(tzinfo=timezone.utc)
                            if r.expires_at.tzinfo is None
                            else r.expires_at
                        )
                        > now
                    ]
                }
        except Exception:
            pass

    active = [
        {
            "id": s["id"],
            "user_agent": s.get("user_agent") or "Browser Session",
            "ip_address": s.get("ip_address") or "unknown",
            "created_at": s.get("created_at"),
            "expires_at": s["expires_at"].isoformat()
            if isinstance(s.get("expires_at"), datetime)
            else None,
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
    if is_db_online():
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
    """Change the authenticated user's password."""
    uid = str(current_user["id"])
    pw_err = validate_password_strength(req.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    new_hash = hash_password(req.new_password)

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                u = db.query(User).filter(User.id == uid).first()
                if u:
                    ok, _ = verify_password(req.current_password, u.password_hash)
                    if not ok:
                        raise HTTPException(
                            status_code=400, detail="Mật khẩu hiện tại không chính xác."
                        )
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
