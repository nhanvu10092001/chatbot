"""Dedicated Nango Personal Tools MCP Server Microservice (`nango-mcp/main.py`).

Runs in its own isolated container (`graph_rag_nango_mcp`, port 8005), exposing
personal workspace tools (Gmail, Google Calendar, Outlook) via the Model Context
Protocol (MCP / JSON-RPC 2.0).

Communicates out-of-process with the local Nango Server (`http://nango-server:3003`)
using Nango Unified Proxy, strictly enforcing per-turn `Connection-Id: {user_id}`
for 100% Zero-Leakage isolation.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
import uuid
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("nango_mcp_server")

# Configuration
NANGO_SERVER_URL = os.getenv("NANGO_SERVER_URL", "http://nango-server:3003").rstrip("/")
NANGO_SECRET_KEY = os.getenv("NANGO_SECRET_KEY", "")
PORT = int(os.getenv("PORT", "8005"))

app = FastAPI(
    title="Nango Dedicated Personal Tools MCP Server",
    description="Dedicated Model Context Protocol (MCP) Server for Personal Services via Nango Unified Proxy",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_private_network=True,
)


def _get_nango_headers(user_id: str, provider_key: str) -> Dict[str, str]:
    """Build required headers for Nango Unified Proxy forwarding."""
    headers = {
        "Content-Type": "application/json",
        "Connection-Id": str(user_id).strip(),
        "Provider-Config-Key": str(provider_key).strip(),
    }
    if NANGO_SECRET_KEY:
        headers["Authorization"] = f"Bearer {NANGO_SECRET_KEY}"
    return headers


# ---------------------------------------------------------------------------
# Tool Catalog & Schemas
# ---------------------------------------------------------------------------

NANGO_MCP_TOOLS_CATALOG: List[Dict[str, Any]] = [
    {
        "name": "gmail_search_emails",
        "description": "Tìm kiếm và đọc danh sách email trong hộp thư Gmail cá nhân của bạn.",
        "category": "personal_mail",
        "category_label": "Email & Calendar",
        "provider": "google-mail",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Từ khóa hoặc cú pháp tìm kiếm email (ví dụ: 'from:boss', 'invoice', 'họp'). Để trống để lấy thư mới nhất.",
                    "default": "",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Số lượng email tối đa cần lấy (1-20).",
                    "default": 5,
                },
            },
        },
    },
    {
        "name": "gmail_send_email",
        "description": "Soạn và gửi email mới thông qua tài khoản Gmail cá nhân của bạn.",
        "category": "personal_mail",
        "category_label": "Email & Calendar",
        "provider": "google-mail",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {
                    "type": "string",
                    "description": "Địa chỉ email người nhận (ví dụ: 'partner@example.com')",
                },
                "subject": {
                    "type": "string",
                    "description": "Tiêu đề email",
                },
                "body": {
                    "type": "string",
                    "description": "Nội dung thư",
                },
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "google_calendar_list_events",
        "description": "Xem các sự kiện và lịch hẹn trong Google Calendar cá nhân của bạn.",
        "category": "personal_calendar",
        "category_label": "Email & Calendar",
        "provider": "google-calendar",
        "input_schema": {
            "type": "object",
            "properties": {
                "time_min": {
                    "type": "string",
                    "description": "Thời gian bắt đầu tìm kiếm (định dạng ISO 8601, ví dụ: '2026-11-10T00:00:00Z').",
                },
                "time_max": {
                    "type": "string",
                    "description": "Thời gian kết thúc tìm kiếm (định dạng ISO 8601).",
                },
            },
        },
    },
    {
        "name": "google_calendar_create_event",
        "description": "Tạo lịch hẹn hoặc sự kiện mới trong Google Calendar cá nhân của bạn.",
        "category": "personal_calendar",
        "category_label": "Email & Calendar",
        "provider": "google-calendar",
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "Tiêu đề sự kiện hoặc cuộc họp",
                },
                "start_time": {
                    "type": "string",
                    "description": "Thời gian bắt đầu (định dạng ISO 8601, ví dụ: '2026-11-11T09:00:00+07:00')",
                },
                "end_time": {
                    "type": "string",
                    "description": "Thời gian kết thúc (định dạng ISO 8601, ví dụ: '2026-11-11T10:00:00+07:00')",
                },
                "description": {
                    "type": "string",
                    "description": "Mô tả chi tiết cuộc họp hoặc địa điểm",
                },
            },
            "required": ["summary", "start_time", "end_time"],
        },
    },
    {
        "name": "outlook_search_emails",
        "description": "Tìm kiếm và đọc danh sách email trong hộp thư Microsoft Outlook cá nhân.",
        "category": "personal_mail",
        "category_label": "Email & Calendar",
        "provider": "microsoft-mail",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Từ khóa tìm kiếm trong Outlook. Để trống để lấy thư mới nhất.",
                    "default": "",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Số lượng email tối đa cần lấy (1-20).",
                    "default": 5,
                },
            },
        },
    },
]

_TOOLS_BY_NAME = {t["name"]: t for t in NANGO_MCP_TOOLS_CATALOG}


# ---------------------------------------------------------------------------
# Tool Execution via Nango Proxy
# ---------------------------------------------------------------------------

async def _exec_gmail_search(user_id: str, args: Dict[str, Any]) -> str:
    query = args.get("query", "")
    max_results = min(max(int(args.get("max_results", 5)), 1), 20)

    headers = _get_nango_headers(user_id, "google-mail")
    params = {"q": query, "maxResults": max_results}

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{NANGO_SERVER_URL}/proxy/gmail/v1/users/me/messages",
            headers=headers,
            params=params,
        )
        if resp.status_code != 200:
            return f"[Gmail Error {resp.status_code}]: {resp.text}"

        data = resp.json()
        messages_meta = data.get("messages", [])
        if not messages_meta:
            return "Không tìm thấy email nào phù hợp với yêu cầu."

        # Fetch snippets for the first few messages
        details = []
        for item in messages_meta[:max_results]:
            msg_id = item.get("id")
            m_resp = await client.get(
                f"{NANGO_SERVER_URL}/proxy/gmail/v1/users/me/messages/{msg_id}",
                headers=headers,
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
            )
            if m_resp.status_code == 200:
                m_data = m_resp.json()
                headers_list = m_data.get("payload", {}).get("headers", [])
                h_map = {h.get("name"): h.get("value") for h in headers_list}
                details.append(
                    f"- **{h_map.get('Subject', '(Không có tiêu đề)')}**\n"
                    f"  Từ: {h_map.get('From', 'N/A')} | Ngày: {h_map.get('Date', 'N/A')}\n"
                    f"  Tóm tắt: {m_data.get('snippet', '')}"
                )

        return f"Tìm thấy {len(details)} email gần nhất:\n\n" + "\n\n".join(details)


async def _exec_gmail_send(user_id: str, args: Dict[str, Any]) -> str:
    to = args.get("to")
    subject = args.get("subject")
    body = args.get("body")
    if not to or not subject or not body:
        return "Lỗi: Thiếu thông tin người nhận (to), tiêu đề (subject) hoặc nội dung (body)."

    msg = MIMEText(body)
    msg["to"] = to
    msg["subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()

    headers = _get_nango_headers(user_id, "google-mail")
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{NANGO_SERVER_URL}/proxy/gmail/v1/users/me/messages/send",
            headers=headers,
            json={"raw": raw},
        )
        if resp.status_code in (200, 201):
            return f"Đã gửi email thành công đến '{to}' với tiêu đề: '{subject}'."
        return f"[Gmail Send Error {resp.status_code}]: {resp.text}"


async def _exec_gcal_list(user_id: str, args: Dict[str, Any]) -> str:
    headers = _get_nango_headers(user_id, "google-calendar")
    params = {"singleEvents": "true", "orderBy": "startTime", "maxResults": 10}
    if args.get("time_min"):
        params["timeMin"] = args["time_min"]
    if args.get("time_max"):
        params["timeMax"] = args["time_max"]

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{NANGO_SERVER_URL}/proxy/calendar/v3/calendars/primary/events",
            headers=headers,
            params=params,
        )
        if resp.status_code != 200:
            return f"[Google Calendar Error {resp.status_code}]: {resp.text}"

        data = resp.json()
        items = data.get("items", [])
        if not items:
            return "Không có sự kiện hoặc cuộc họp nào trong khung giờ này."

        events = []
        for ev in items:
            summary = ev.get("summary", "(Không có tiêu đề)")
            start = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date")
            end = ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date")
            location = ev.get("location")
            loc_str = f" tại {location}" if location else ""
            events.append(f"- **{summary}**: Từ {start} đến {end}{loc_str}")

        return f"Danh sách {len(events)} sự kiện trong lịch:\n\n" + "\n".join(events)


async def _exec_gcal_create(user_id: str, args: Dict[str, Any]) -> str:
    summary = args.get("summary")
    start_time = args.get("start_time")
    end_time = args.get("end_time")
    desc = args.get("description", "")

    headers = _get_nango_headers(user_id, "google-calendar")
    payload = {
        "summary": summary,
        "description": desc,
        "start": {"dateTime": start_time},
        "end": {"dateTime": end_time},
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{NANGO_SERVER_URL}/proxy/calendar/v3/calendars/primary/events",
            headers=headers,
            json=payload,
        )
        if resp.status_code in (200, 201):
            return f"Đã tạo thành công sự kiện '{summary}' vào lịch từ {start_time} đến {end_time}."
        return f"[Google Calendar Create Error {resp.status_code}]: {resp.text}"


async def _exec_outlook_search(user_id: str, args: Dict[str, Any]) -> str:
    query = args.get("query", "")
    max_results = min(max(int(args.get("max_results", 5)), 1), 20)

    headers = _get_nango_headers(user_id, "microsoft-mail")
    params = {"$top": str(max_results), "$select": "subject,from,receivedDateTime,bodyPreview"}
    if query:
        params["$search"] = f'"{query}"'

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{NANGO_SERVER_URL}/proxy/v1.0/me/messages",
            headers=headers,
            params=params,
        )
        if resp.status_code != 200:
            return f"[Outlook Error {resp.status_code}]: {resp.text}"

        data = resp.json()
        messages = data.get("value", [])
        if not messages:
            return "Không tìm thấy email nào trong Outlook."

        details = []
        for m in messages:
            sender = m.get("from", {}).get("emailAddress", {}).get("address", "N/A")
            details.append(
                f"- **{m.get('subject', '(Không có tiêu đề)')}**\n"
                f"  Từ: {sender} | Ngày: {m.get('receivedDateTime', 'N/A')}\n"
                f"  Tóm tắt: {m.get('bodyPreview', '')}"
            )
        return f"Tìm thấy {len(details)} email gần nhất trong Outlook:\n\n" + "\n\n".join(details)


_EXEC_DISPATCH = {
    "gmail_search_emails": _exec_gmail_search,
    "gmail_send_email": _exec_gmail_send,
    "google_calendar_list_events": _exec_gcal_list,
    "google_calendar_create_event": _exec_gcal_create,
    "outlook_search_emails": _exec_outlook_search,
}


# ---------------------------------------------------------------------------
# MCP Endpoints
# ---------------------------------------------------------------------------

@app.get("/")
@app.get("/health")
async def health_check() -> Dict[str, Any]:
    """Healthcheck endpoint for Docker Compose probes."""
    return {
        "status": "healthy",
        "service": "nango-mcp-server",
        "container": "nango-mcp",
        "protocol": "mcp/jsonrpc-2.0",
        "version": "1.0.0",
        "nango_server_url": NANGO_SERVER_URL,
        "tools_count": len(NANGO_MCP_TOOLS_CATALOG),
        "tools": [t["name"] for t in NANGO_MCP_TOOLS_CATALOG],
    }


@app.get("/mcp/tools/list")
@app.post("/mcp/tools/list")
async def list_mcp_tools() -> Dict[str, Any]:
    """Return all registered Nango personal MCP tools and their schemas."""
    return {
        "tools": NANGO_MCP_TOOLS_CATALOG,
    }


@app.post("/mcp/tools/call")
async def call_mcp_tool(request: Request) -> Dict[str, Any]:
    """Execute a personal tool remotely via Nango Unified Proxy with Zero-Leakage isolation."""
    t0 = time.perf_counter()
    try:
        body = await request.json()
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32700, "message": f"Parse error: {str(exc)}"},
        }

    rpc_id = body.get("id") or str(uuid.uuid4())
    params = body.get("params") or {}
    tool_name = params.get("name")
    arguments = params.get("arguments") or {}

    meta = params.get("_meta") or {}
    configurable = meta.get("configurable") or {}
    user_id = configurable.get("user_id")

    # Enforce Zero-Leakage: user_id is mandatory
    if not user_id:
        logger.warning(f"Rejected tool call '{tool_name}' without user_id in configurable")
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {
                "code": -32001,
                "message": "Zero-Leakage Violation: 'user_id' is required in _meta.configurable to execute personal tools.",
            },
        }

    handler = _EXEC_DISPATCH.get(tool_name)
    if not handler:
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": -32601, "message": f"Tool '{tool_name}' not found on Nango MCP Server"},
        }

    try:
        res = await handler(user_id=str(user_id), args=arguments)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.info(f"[Nango MCP] tool='{tool_name}' user='{user_id}' completed in {elapsed_ms}ms")
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "content": [{"type": "text", "text": str(res)}],
                "isError": False,
            },
        }
    except Exception as exc:
        logger.error(f"[Nango MCP Error] tool='{tool_name}' user='{user_id}': {exc}", exc_info=True)
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "content": [{"type": "text", "text": f"Lỗi khi thực thi công cụ '{tool_name}': {str(exc)}"}],
                "isError": True,
            },
        }


@app.get("/sse-mcp")
async def sse_mcp_endpoint(request: Request):
    """Standard Model Context Protocol Server-Sent Events (SSE) transport endpoint."""
    from sse_starlette.sse import EventSourceResponse

    async def event_generator():
        yield {
            "event": "endpoint",
            "data": "/mcp/tools/call",
        }
        while True:
            if await request.is_disconnected():
                break
            await asyncio.sleep(15.0)
            yield {"event": "ping", "data": "keep-alive"}

    return EventSourceResponse(event_generator())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=False)
