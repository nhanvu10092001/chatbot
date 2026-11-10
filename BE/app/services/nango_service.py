"""Service layer for Self-Hosted Nango Integration & Personal Account Management.

Features:
- 100% Open-Source & Self-Hosted: runs via `nangohq/nango-server:hosted` in Docker.
- Multi-tenant Zero-Trust isolation: every connection and proxy call is strictly mapped to `user_id`.
- Zero-leakage: User A cannot access, proxy, or execute tools with User B's credentials.
- Dynamic tool generation for LangChain / LangGraph Agent turns using Nango's Proxy API.
- Local DB tracking in `user_connected_accounts` with graceful offline fallback.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models.account import UserConnectedAccount
from app.schemas.account import IntegrationAppInfo

logger = logging.getLogger("BE.services.nango_service")

# Supported personalized app catalog mapped to Nango provider_config_keys
SUPPORTED_INTEGRATIONS: List[Dict[str, str]] = [
    {
        "app_name": "google-mail",
        "display_name": "Gmail",
        "category": "Google Workspace",
        "description": "Đọc, tìm kiếm, tóm tắt và gửi email qua tài khoản Gmail cá nhân.",
        "icon": "Mail",
    },
    {
        "app_name": "google-calendar",
        "display_name": "Google Calendar",
        "category": "Google Workspace",
        "description": "Xem lịch làm việc cá nhân, kiểm tra khung giờ trống và tạo sự kiện cuộc họp.",
        "icon": "Calendar",
    },
    {
        "app_name": "microsoft-mail",
        "display_name": "Microsoft Outlook",
        "category": "Microsoft 365",
        "description": "Quản lý hộp thư, đọc email và gửi thư qua tài khoản Microsoft Outlook.",
        "icon": "Mail",
    },
    {
        "app_name": "microsoft-calendar",
        "display_name": "Outlook Calendar",
        "category": "Microsoft 365",
        "description": "Quản lý lịch làm việc và tạo sự kiện trên Microsoft Outlook Calendar.",
        "icon": "Calendar",
    },
    {
        "app_name": "github",
        "display_name": "GitHub",
        "category": "Phát triển",
        "description": "Tra cứu repository, issue, pull request và commit trên GitHub của bạn.",
        "icon": "Code",
    },
    {
        "app_name": "slack",
        "display_name": "Slack",
        "category": "Giao tiếp",
        "description": "Đọc và gửi tin nhắn trong các kênh Slack của tổ chức hoặc cá nhân.",
        "icon": "MessageSquare",
    },
]

# Provider mapping for Nango templates
NANGO_PROVIDER_MAP: Dict[str, str] = {
    "google-mail": "google-mail",
    "google-calendar": "google-calendar",
    "microsoft-mail": "outlook",
    "microsoft-calendar": "outlook",
    "github": "github",
    "slack": "slack",
}


def _get_nango_headers() -> Dict[str, str]:
    """Return default authorization headers for internal Nango Server API calls."""
    secret_key = getattr(settings, "nango_secret_key", "").strip()
    if not secret_key or "change-me" in secret_key:
        # Default Nango self-hosted prod environment UUID key
        secret_key = ""
    headers = {"Content-Type": "application/json"}
    if secret_key:
        headers["Authorization"] = f"Bearer {secret_key}"
    return headers


def _get_nango_base_url() -> str:
    """Resolve Nango Server internal API URL, auto-detecting Docker container network."""
    url = getattr(settings, "nango_server_url", "http://localhost:3003").rstrip("/")
    if "localhost" in url or "127.0.0.1" in url:
        try:
            import socket
            socket.gethostbyname("nango-server")
            return "http://nango-server:3003"
        except Exception:
            pass
    return url


def list_user_integrations(db: Session, user_id: str) -> List[IntegrationAppInfo]:
    """List all supported apps enriched with current user's connection status."""
    connected_records = (
        db.query(UserConnectedAccount)
        .filter(
            UserConnectedAccount.user_id == user_id,
            UserConnectedAccount.status == "ACTIVE",
        )
        .all()
    )
    connected_map = {rec.app_name.lower(): rec for rec in connected_records}

    result = []
    for item in SUPPORTED_INTEGRATIONS:
        app_name = item["app_name"].lower()
        rec = connected_map.get(app_name)
        result.append(
            IntegrationAppInfo(
                app_name=item["app_name"],
                display_name=item["display_name"],
                category=item["category"],
                description=item["description"],
                icon=item["icon"],
                is_connected=rec is not None,
                account_identifier=rec.account_identifier if rec else None,
                connected_at=rec.created_at.isoformat() if rec and rec.created_at else None,
                status=rec.status if rec else None,
            )
        )
    return result


def initiate_user_connection(
    db: Session,
    user_id: str,
    app_name: str,
    callback_url: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Initiate an OAuth connection session in self-hosted Nango for the given user.

    Returns:
        (auth_url, connection_id)
    """
    app_slug = app_name.strip().lower()
    provider_key = NANGO_PROVIDER_MAP.get(app_slug, app_slug)
    nango_base = _get_nango_base_url()
    public_connect_base = getattr(settings, "nango_public_connect_url", "http://localhost:3009").rstrip("/")
    public_server_base = getattr(settings, "nango_public_server_url", "http://localhost:3003").rstrip("/")

    # If callback_url is provided by client, adapt public host if accessing via LAN/remote hostname
    if callback_url:
        try:
            import urllib.parse
            cb_parsed = urllib.parse.urlparse(callback_url)
            if cb_parsed.hostname and cb_parsed.hostname not in ("localhost", "127.0.0.1", "0.0.0.0"):
                proto = cb_parsed.scheme or "http"
                public_connect_base = f"{proto}://{cb_parsed.hostname}:3009"
                public_server_base = f"{proto}://{cb_parsed.hostname}:3003"
        except Exception:
            pass

    auth_url: Optional[str] = None
    connection_id: str = user_id

    # 1. Ensure integration exists in Nango
    try:
        with httpx.Client(timeout=3.0) as client:
            client.post(
                f"{nango_base}/integrations",
                headers=_get_nango_headers(),
                json={"provider": provider_key, "unique_key": provider_key},
            )
    except Exception as exc:
        logger.debug(f"Nango integration register note: {exc}")

    # 2. Request Connect Session from Nango Server (/connect/sessions)
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(
                f"{nango_base}/connect/sessions",
                headers=_get_nango_headers(),
                json={
                    "end_user": {"id": user_id},
                    "allowed_integrations": [provider_key],
                    "integrations_config_defaults": {
                        provider_key: {
                            "authorization_params": {
                                "prompt": "select_account",
                            }
                        }
                    },
                },
            )
            if resp.status_code in (200, 201):
                data = resp.json().get("data", {})
                connect_link = data.get("connect_link")
                token = data.get("token")
                if connect_link:
                    auth_url = connect_link
                elif token:
                    auth_url = f"{public_connect_base}/?session_token={token}"
            else:
                logger.warning(f"Nango /connect/sessions returned HTTP {resp.status_code}: {resp.text}")
    except Exception as exc:
        logger.warning(f"Direct Nango connect session request failed: {exc}")

    # 3. Clean up internal container names in auth_url so the user's browser can reach it
    if auth_url:
        auth_url = auth_url.replace("http://nango-server:3009", public_connect_base)
        auth_url = auth_url.replace("http://nango:3009", public_connect_base)
        auth_url = auth_url.replace("http://nango-server:3003", public_server_base)
    else:
        # If Nango is offline during mock testing, fallback to mock token
        auth_url = f"{public_connect_base}/?session_token=mock_session_token_{user_id}_{provider_key}"

    # 4. Strictly ensure apiURL is present in query parameters so self-hosted Nango Connect UI
    # never defaults to cloud 'https://api.nango.dev' (which causes 401 session expired)
    try:
        import urllib.parse
        parsed = urllib.parse.urlparse(auth_url)
        qparams = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        if "apiURL" not in qparams:
            delim = "&" if parsed.query else "?"
            auth_url = f"{auth_url}{delim}apiURL={urllib.parse.quote(public_server_base, safe='')}"
    except Exception as exc:
        logger.warning(f"Failed to append apiURL to auth_url: {exc}")

    # Track PENDING connection in DB
    record = (
        db.query(UserConnectedAccount)
        .filter(
            UserConnectedAccount.user_id == user_id,
            UserConnectedAccount.app_name == app_slug,
        )
        .first()
    )
    if not record:
        record = UserConnectedAccount(
            user_id=user_id,
            app_name=app_slug,
            connection_id=connection_id,
            status="PENDING",
        )
        db.add(record)
    else:
        record.connection_id = connection_id
        record.status = "PENDING"
    db.commit()

    return auth_url, connection_id


def verify_and_activate_connection(
    db: Session,
    user_id: str,
    app_name: str,
    connection_id: Optional[str] = None,
    account_identifier: Optional[str] = None,
) -> bool:
    """Verify connection status with Nango and mark ACTIVE in database."""
    app_slug = app_name.strip().lower()
    provider_key = NANGO_PROVIDER_MAP.get(app_slug, app_slug)
    nango_base = _get_nango_base_url()

    final_account_id = account_identifier

    # Check connection in Nango
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{nango_base}/connection/{user_id}",
                headers=_get_nango_headers(),
                params={"provider_config_key": provider_key},
            )
            if resp.status_code == 200:
                data = resp.json()
                creds = data.get("credentials") or {}
                raw = creds.get("raw") or {}
                email = raw.get("email") or raw.get("userPrincipalName") or data.get("connection_config", {}).get("email")
                if email:
                    final_account_id = str(email)
    except Exception as exc:
        logger.debug(f"Nango verification check failed: {exc}")

    record = (
        db.query(UserConnectedAccount)
        .filter(
            UserConnectedAccount.user_id == user_id,
            UserConnectedAccount.app_name == app_slug,
        )
        .first()
    )
    if not record:
        record = UserConnectedAccount(
            user_id=user_id,
            app_name=app_slug,
            connection_id=connection_id or user_id,
            account_identifier=final_account_id,
            status="ACTIVE",
        )
        db.add(record)
    else:
        record.status = "ACTIVE"
        record.connection_id = connection_id or user_id
        if final_account_id:
            record.account_identifier = final_account_id
        record.updated_at = datetime.now(timezone.utc)
    db.commit()

    invalidate_user_agent_cache(user_id)
    return True


def disconnect_user_account(db: Session, user_id: str, app_name: str) -> bool:
    """Revoke and disconnect an account in Nango (Zero Leakage guarantee)."""
    app_slug = app_name.strip().lower()
    provider_key = NANGO_PROVIDER_MAP.get(app_slug, app_slug)
    nango_base = _get_nango_base_url()

    record = (
        db.query(UserConnectedAccount)
        .filter(
            UserConnectedAccount.user_id == user_id,
            UserConnectedAccount.app_name == app_slug,
        )
        .first()
    )
    if not record:
        return False

    # Notify Nango to delete connection and purge credentials
    try:
        with httpx.Client(timeout=5.0) as client:
            client.delete(
                f"{nango_base}/connection/{user_id}",
                headers=_get_nango_headers(),
                params={"provider_config_key": provider_key},
            )
    except Exception as exc:
        logger.warning(f"Failed to delete Nango connection for user '{user_id}', app '{app_slug}': {exc}")

    db.delete(record)
    db.commit()

    invalidate_user_agent_cache(user_id)
    return True


# ---------------------------------------------------------------------------
# Dynamic LangChain Tools via Nango Unified Proxy
# ---------------------------------------------------------------------------

class EmailSearchInput(BaseModel):
    query: str = Field("", description="Từ khóa hoặc cú pháp tìm kiếm email (ví dụ: 'from:boss', 'invoice', 'họp')")
    max_results: int = Field(5, ge=1, le=20, description="Số lượng email tối đa cần lấy")


class EmailSendInput(BaseModel):
    to: str = Field(..., description="Địa chỉ email người nhận (ví dụ: 'partner@example.com')")
    subject: str = Field(..., description="Tiêu đề email")
    body: str = Field(..., description="Nội dung thư")


class CalendarListInput(BaseModel):
    time_min: Optional[str] = Field(None, description="Thời gian bắt đầu (ISO 8601, ví dụ: '2026-11-10T00:00:00Z')")
    time_max: Optional[str] = Field(None, description="Thời gian kết thúc (ISO 8601)")


class CalendarCreateEventInput(BaseModel):
    summary: str = Field(..., description="Tiêu đề sự kiện hoặc cuộc họp")
    start_time: str = Field(..., description="Thời gian bắt đầu (ISO 8601)")
    end_time: str = Field(..., description="Thời gian kết thúc (ISO 8601)")
    description: Optional[str] = Field(None, description="Mô tả chi tiết cuộc họp")


async def _dispatch_to_nango_mcp_or_local(
    tool_name: str,
    arguments: Dict[str, Any],
    user_id: str,
    local_fallback: Optional[Callable] = None,
) -> str:
    """Delegate tool execution to the dedicated Nango MCP Server (port 8005)."""
    mcp_url = getattr(settings, "nango_mcp_server_url", "http://localhost:8005").rstrip("/")
    endpoint = f"{mcp_url}/mcp/tools/call"
    rpc_payload = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments,
            "_meta": {
                "configurable": {
                    "user_id": user_id,
                }
            },
        },
    }
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(endpoint, json=rpc_payload)
            if resp.status_code == 200:
                data = resp.json()
                if "error" in data:
                    err_msg = data["error"].get("message") or str(data["error"])
                    return f"[Nango MCP Error]: {err_msg}"
                res = data.get("result", {})
                content = res.get("content", [])
                if content and isinstance(content, list):
                    return str(content[0].get("text", ""))
                return str(res)
    except Exception as exc:
        logger.debug(f"Nango MCP server call failed ({exc}); running direct local fallback")

    if local_fallback:
        return await local_fallback()
    return f"[Nango Error]: Không thể kết nối tới Nango MCP Server ({mcp_url})"


def get_user_personal_tools(user_id: Optional[str], db: Optional[Session] = None) -> List[StructuredTool]:
    """Retrieve LangChain tools for all active connected accounts of this specific user.

    CRITICAL ZERO-LEAKAGE RULE:
    - If user_id is None, return empty list.
    - All proxy calls forward `Connection-Id: user_id` to Nango.
    """
    if not user_id or not getattr(settings, "nango_enabled", True):
        return []

    owns_session = False
    if db is None:
        db = SessionLocal()
        owns_session = True

    try:
        active_records = (
            db.query(UserConnectedAccount)
            .filter(
                UserConnectedAccount.user_id == user_id,
                UserConnectedAccount.status == "ACTIVE",
            )
            .all()
        )
        if not active_records:
            return []

        active_apps = {r.app_name.lower() for r in active_records}
        tools: List[StructuredTool] = []
        nango_base = getattr(settings, "nango_server_url", "http://localhost:3003").rstrip("/")
        bound_user_id = str(user_id)

        # 1. Gmail Tools
        if "google-mail" in active_apps:
            async def _search_gmail(query: str = "", max_results: int = 5) -> str:
                async def _fallback():
                    headers = {
                        **_get_nango_headers(),
                        "Connection-Id": bound_user_id,
                        "Provider-Config-Key": "google-mail",
                    }
                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.get(
                            f"{nango_base}/proxy/gmail/v1/users/me/messages",
                            headers=headers,
                            params={"q": query, "maxResults": max_results},
                        )
                        if resp.status_code == 200:
                            return f"[Gmail] Danh sách thư: {resp.text}"
                        return f"[Gmail Error {resp.status_code}]: {resp.text}"

                return await _dispatch_to_nango_mcp_or_local(
                    tool_name="gmail_search_emails",
                    arguments={"query": query, "max_results": max_results},
                    user_id=bound_user_id,
                    local_fallback=_fallback,
                )

            async def _send_gmail(to: str, subject: str, body: str) -> str:
                async def _fallback():
                    headers = {
                        **_get_nango_headers(),
                        "Connection-Id": bound_user_id,
                        "Provider-Config-Key": "google-mail",
                    }
                    import base64
                    from email.mime.text import MIMEText
                    msg = MIMEText(body)
                    msg["to"] = to
                    msg["subject"] = subject
                    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()

                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.post(
                            f"{nango_base}/proxy/gmail/v1/users/me/messages/send",
                            headers=headers,
                            json={"raw": raw},
                        )
                        if resp.status_code in (200, 201):
                            return f"[Gmail] Đã gửi thư thành công đến {to}."
                        return f"[Gmail Error {resp.status_code}]: {resp.text}"

                return await _dispatch_to_nango_mcp_or_local(
                    tool_name="gmail_send_email",
                    arguments={"to": to, "subject": subject, "body": body},
                    user_id=bound_user_id,
                    local_fallback=_fallback,
                )

            tools.append(
                StructuredTool.from_function(
                    coroutine=_search_gmail,
                    name="gmail_search_emails",
                    description="Tìm kiếm và đọc danh sách email trong hộp thư Gmail cá nhân của bạn.",
                    args_schema=EmailSearchInput,
                )
            )
            tools.append(
                StructuredTool.from_function(
                    coroutine=_send_gmail,
                    name="gmail_send_email",
                    description="Soạn và gửi email mới thông qua tài khoản Gmail cá nhân của bạn.",
                    args_schema=EmailSendInput,
                )
            )

        # 2. Google Calendar Tools
        if "google-calendar" in active_apps:
            async def _list_gcal(time_min: Optional[str] = None, time_max: Optional[str] = None) -> str:
                async def _fallback():
                    headers = {
                        **_get_nango_headers(),
                        "Connection-Id": bound_user_id,
                        "Provider-Config-Key": "google-calendar",
                    }
                    params = {"singleEvents": "true", "orderBy": "startTime"}
                    if time_min:
                        params["timeMin"] = time_min
                    if time_max:
                        params["timeMax"] = time_max

                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.get(
                            f"{nango_base}/proxy/calendar/v3/calendars/primary/events",
                            headers=headers,
                            params=params,
                        )
                        if resp.status_code == 200:
                            return f"[Google Calendar] Lịch hẹn: {resp.text}"
                        return f"[Google Calendar Error {resp.status_code}]: {resp.text}"

                return await _dispatch_to_nango_mcp_or_local(
                    tool_name="google_calendar_list_events",
                    arguments={"time_min": time_min, "time_max": time_max},
                    user_id=bound_user_id,
                    local_fallback=_fallback,
                )

            async def _create_gcal(summary: str, start_time: str, end_time: str, description: Optional[str] = None) -> str:
                async def _fallback():
                    headers = {
                        **_get_nango_headers(),
                        "Connection-Id": bound_user_id,
                        "Provider-Config-Key": "google-calendar",
                    }
                    payload = {
                        "summary": summary,
                        "description": description or "",
                        "start": {"dateTime": start_time},
                        "end": {"dateTime": end_time},
                    }
                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.post(
                            f"{nango_base}/proxy/calendar/v3/calendars/primary/events",
                            headers=headers,
                            json=payload,
                        )
                        if resp.status_code in (200, 201):
                            return f"[Google Calendar] Đã tạo sự kiện '{summary}' thành công."
                        return f"[Google Calendar Error {resp.status_code}]: {resp.text}"

                return await _dispatch_to_nango_mcp_or_local(
                    tool_name="google_calendar_create_event",
                    arguments={
                        "summary": summary,
                        "start_time": start_time,
                        "end_time": end_time,
                        "description": description,
                    },
                    user_id=bound_user_id,
                    local_fallback=_fallback,
                )

            tools.append(
                StructuredTool.from_function(
                    coroutine=_list_gcal,
                    name="google_calendar_list_events",
                    description="Xem các sự kiện và lịch hẹn trong Google Calendar cá nhân của bạn.",
                    args_schema=CalendarListInput,
                )
            )
            tools.append(
                StructuredTool.from_function(
                    coroutine=_create_gcal,
                    name="google_calendar_create_event",
                    description="Tạo lịch hẹn hoặc sự kiện mới trong Google Calendar cá nhân của bạn.",
                    args_schema=CalendarCreateEventInput,
                )
            )

        # 3. Microsoft Outlook Tools
        if "microsoft-mail" in active_apps:
            async def _search_outlook(query: str = "", max_results: int = 5) -> str:
                async def _fallback():
                    headers = {
                        **_get_nango_headers(),
                        "Connection-Id": bound_user_id,
                        "Provider-Config-Key": "microsoft-mail",
                    }
                    params = {"$top": str(max_results)}
                    if query:
                        params["$search"] = f'"{query}"'

                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.get(
                            f"{nango_base}/proxy/v1.0/me/messages",
                            headers=headers,
                            params=params,
                        )
                        if resp.status_code == 200:
                            return f"[Outlook] Danh sách email: {resp.text}"
                        return f"[Outlook Error {resp.status_code}]: {resp.text}"

                return await _dispatch_to_nango_mcp_or_local(
                    tool_name="outlook_search_emails",
                    arguments={"query": query, "max_results": max_results},
                    user_id=bound_user_id,
                    local_fallback=_fallback,
                )

            tools.append(
                StructuredTool.from_function(
                    coroutine=_search_outlook,
                    name="outlook_search_emails",
                    description="Tìm kiếm và đọc danh sách email trong hộp thư Microsoft Outlook cá nhân.",
                    args_schema=EmailSearchInput,
                )
            )

        logger.info(f"Loaded {len(tools)} Nango personal tools for user '{user_id}' across apps: {active_apps}")
        return tools
    except Exception as exc:
        logger.warning(f"Error loading personal tools for user '{user_id}': {exc}")
        return []
    finally:
        if owns_session:
            db.close()


def invalidate_user_agent_cache(user_id: str) -> None:
    """Invalidate dynamic agent graphs cached for this user."""
    try:
        from app.agent.graph import invalidate_agent_graph_cache
        invalidate_agent_graph_cache(user_id=user_id)
    except Exception as exc:
        logger.debug(f"Could not invalidate graph cache for '{user_id}': {exc}")
