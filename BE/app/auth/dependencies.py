"""FastAPI dependencies for enforcing Zero-Trust Authentication and Admin RBAC."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import Cookie, Depends, Header, HTTPException, Query

from app.auth.security import REFRESH_COOKIE_NAME


def extract_bearer_or_api_key(
    authorization: Optional[str] = None,
    x_api_key: Optional[str] = None,
    query_token: Optional[str] = None,
    query_api_key: Optional[str] = None,
) -> Optional[str]:
    """Extract JWT Bearer token or API Key from headers or query parameters."""
    if authorization and authorization.strip():
        raw = authorization.strip()
        if raw.lower().startswith("bearer "):
            return raw[7:].strip()
        return raw
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if query_token and query_token.strip():
        return query_token.strip()
    if query_api_key and query_api_key.strip():
        return query_api_key.strip()
    return None


async def get_current_user(
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    api_key: Optional[str] = Query(default=None),
    refresh_cookie: Optional[str] = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
) -> Dict[str, Any]:
    """Mandatory FastAPI dependency that resolves and validates the current authenticated user.

    Accepts:
    1. `Authorization: Bearer <jwt_or_api_key>`
    2. `X-API-Key: <api_key_or_jwt>`
    3. `?token=<jwt>` or `?api_key=<api_key>` (used by WebSocket handshake or `<img>` binary streaming)
    4. Active `HttpOnly` refresh cookie (`claude_refresh_token`) for same-origin `<img>` binary streaming
    """
    from app.routers.auth_admin_router import (
        resolve_user_from_refresh_cookie,
        verify_token_or_api_key,
    )

    credential = extract_bearer_or_api_key(
        authorization=authorization,
        x_api_key=x_api_key,
        query_token=token,
        query_api_key=api_key,
    )

    if credential:
        res = verify_token_or_api_key(credential, increment_usage=False)
        if res.get("valid"):
            return res
        raise HTTPException(
            status_code=401,
            detail=res.get("error", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại."),
        )

    if refresh_cookie and refresh_cookie.strip():
        cookie_res = resolve_user_from_refresh_cookie(refresh_cookie.strip())
        if cookie_res and cookie_res.get("valid"):
            return cookie_res

    raise HTTPException(
        status_code=401,
        detail="Yêu cầu đăng nhập. Vui lòng đăng nhập để sử dụng hệ thống.",
    )


async def get_optional_user(
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    api_key: Optional[str] = Query(default=None),
) -> Optional[Dict[str, Any]]:
    """Optional user resolver returning None if unauthenticated."""
    from app.routers.auth_admin_router import verify_token_or_api_key

    credential = extract_bearer_or_api_key(
        authorization=authorization,
        x_api_key=x_api_key,
        query_token=token,
        query_api_key=api_key,
    )
    if not credential:
        return None
    res = verify_token_or_api_key(credential, increment_usage=False)
    return res if res.get("valid") else None


async def require_admin(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Mandatory FastAPI dependency that requires the authenticated user to hold `role == 'admin'`."""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=403,
            detail="Quyền truy cập bị từ chối. Chỉ Quản trị viên (Admin) mới được phép thực hiện thao tác này.",
        )
    return current_user
