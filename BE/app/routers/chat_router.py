"""FastAPI router for WebSocket-based chat streaming (`/ws/chat`)."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.auth.security import create_access_token
from app.schemas.chat import Message
from app.services.auth_service import resolve_user_from_refresh_cookie
from app.services.chat_stream_service import (
    ThinkingTagSplitter,
    _ThinkingTagSplitter,
    _build_attachment_context,
    _build_daily_runtime_context,
    _build_turn_feature_directives,
    _parse_citations_from_output,
    _stream_to_ws,
    safe_json_dumps,
    sanitize_tool_input,
    stream_chat_to_ws,
)

logger = logging.getLogger("BE.routers.chat_router")

router = APIRouter()

__all__ = [
    "router",
    "ws_chat",
    "stream_chat_to_ws",
    "_stream_to_ws",
    "ThinkingTagSplitter",
    "_ThinkingTagSplitter",
    "_build_attachment_context",
    "_build_daily_runtime_context",
    "_build_turn_feature_directives",
    "_parse_citations_from_output",
    "safe_json_dumps",
    "sanitize_tool_input",
]


@router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
    """Handle real-time full-duplex chat streaming and turn cancellation over WebSocket."""
    await websocket.accept()
    streaming_task: asyncio.Task | None = None

    try:
        while True:
            raw = await websocket.receive_json()
            msg_type = raw.get("type")

            if msg_type == "chat":
                if streaming_task and not streaming_task.done():
                    streaming_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await streaming_task

                raw_messages = raw.get("messages", [])
                session_id = raw.get("session_id") or raw.get("conversation_id")
                user_id = raw.get("user_id")
                selected_file_ids = raw.get("selected_file_ids") or []
                model_id = raw.get("model_id") or raw.get("model")
                thinking_mode = bool(raw.get("thinking_mode", False))
                enabled_tools = raw.get("enabled_tools")
                skill_ids = raw.get("skill_ids") or []
                response_style = raw.get("response_style") or "normal"
                project_id = raw.get("project_id")
                api_key = (
                    raw.get("access_token")
                    or raw.get("api_key")
                    or websocket.query_params.get("token")
                    or websocket.query_params.get("api_key")
                )
                if not api_key:
                    rt_cookie = websocket.cookies.get("claude_refresh_token")
                    if rt_cookie:
                        cookie_user = resolve_user_from_refresh_cookie(rt_cookie)
                        if cookie_user and cookie_user.get("valid"):
                            user_id = str(cookie_user.get("id"))
                            api_key, _ = create_access_token(cookie_user)

                if not api_key or not str(api_key).strip():
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "Yêu cầu đăng nhập. Vui lòng đăng nhập để sử dụng hệ thống chat.",
                        }
                    )
                    continue

                generate_title = raw.get("generate_title")
                cfg_obj = raw.get("config") or {}
                custom_sys = cfg_obj.get("systemInstruction") if isinstance(cfg_obj, dict) else None
                temp_val = cfg_obj.get("temperature") if isinstance(cfg_obj, dict) else None

                messages = [Message(**m) if isinstance(m, dict) else m for m in raw_messages]
                streaming_task = asyncio.create_task(
                    stream_chat_to_ws(
                        websocket,
                        messages,
                        session_id=session_id,
                        user_id=user_id,
                        selected_file_ids=selected_file_ids,
                        model_id=model_id,
                        thinking_mode=thinking_mode,
                        enabled_tools=enabled_tools,
                        skill_ids=skill_ids,
                        response_style=response_style,
                        project_id=project_id,
                        api_key=api_key,
                        custom_system_instruction=custom_sys,
                        temperature=float(temp_val) if temp_val is not None else None,
                        generate_title=generate_title,
                    )
                )

            elif msg_type == "cancel":
                if streaming_task and not streaming_task.done():
                    streaming_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await streaming_task
                    await websocket.send_json({"type": "cancelled"})

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
        if streaming_task and not streaming_task.done():
            streaming_task.cancel()
            with suppress(asyncio.CancelledError):
                await streaming_task
