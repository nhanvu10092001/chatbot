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
    _build_attachment_context,
    _build_daily_runtime_context,
    _build_turn_feature_directives,
    _parse_citations_from_output,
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
    "ThinkingTagSplitter",
    "_build_attachment_context",
    "_build_daily_runtime_context",
    "_build_turn_feature_directives",
    "_parse_citations_from_output",
    "safe_json_dumps",
    "sanitize_tool_input",
]


@router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
    """Handle real-time full-duplex chat streaming and per-session concurrent execution over WebSocket."""
    await websocket.accept()
    streaming_tasks: dict[str, asyncio.Task] = {}

    try:
        while True:
            raw = await websocket.receive_json()
            msg_type = raw.get("type")

            if msg_type == "chat":
                raw_messages = raw.get("messages", [])
                session_id = raw.get("session_id") or raw.get("conversation_id")
                task_key = str(session_id or "default")

                # Only cancel an existing task if it belongs to the exact same session_id.
                # Mark as superseded so the cancelled task does not emit a spurious {"type": "cancelled"} frame.
                existing_task = streaming_tasks.get(task_key)
                if existing_task and not existing_task.done():
                    setattr(existing_task, "_superseded", True)
                    existing_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await existing_task

                user_id = raw.get("user_id") or websocket.query_params.get("user_id")
                selected_file_ids = raw.get("selected_file_ids") or []
                model_id = raw.get("model_id") or raw.get("model")
                thinking_mode = bool(raw.get("thinking_mode", False))
                enabled_tools = raw.get("enabled_tools")
                skill_ids = raw.get("skill_ids") or []
                response_style = raw.get("response_style") or "normal"
                project_id = raw.get("project_id")
                thread_id = raw.get("thread_id")
                api_key = (
                    raw.get("access_token")
                    or raw.get("token")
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
                    err_payload = {
                        "type": "error",
                        "error": "Yêu cầu đăng nhập. Vui lòng đăng nhập để sử dụng hệ thống chat.",
                    }
                    if session_id:
                        err_payload["session_id"] = session_id
                    await websocket.send_json(err_payload)
                    continue

                # Ensure user_id is properly resolved from validated credential
                if not user_id or not str(user_id).strip():
                    from app.services.auth_service import verify_token_or_api_key
                    auth_res = verify_token_or_api_key(api_key, increment_usage=False)
                    if auth_res.get("valid"):
                        user_id = str(auth_res.get("id") or auth_res.get("user_id") or "")
                    else:
                        err_payload = {
                            "type": "error",
                            "error": auth_res.get("error", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn."),
                        }
                        if session_id:
                            err_payload["session_id"] = session_id
                        await websocket.send_json(err_payload)
                        continue

                from app.agent.llm import is_llm_api_key_configured
                if not is_llm_api_key_configured(user_id=user_id):
                    err_payload = {
                        "type": "error",
                        "error": "Bạn chưa cấu hình Nhà cung cấp LLM (Provider, API Key, Model). Vui lòng vào Cài đặt (Settings) -> mục 'Nhà cung cấp AI' để cấu hình trước khi bắt đầu chat.",
                        "error_code": "LLM_NOT_CONFIGURED",
                    }
                    if session_id:
                        err_payload["session_id"] = session_id
                    await websocket.send_json(err_payload)
                    continue

                generate_title = raw.get("generate_title")
                cfg_obj = raw.get("config") or {}
                custom_sys = cfg_obj.get("systemInstruction") if isinstance(cfg_obj, dict) else None
                temp_val = cfg_obj.get("temperature") if isinstance(cfg_obj, dict) else None

                messages = [Message(**m) if isinstance(m, dict) else m for m in raw_messages]
                task = asyncio.create_task(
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
                        thread_id=thread_id,
                    )
                )
                streaming_tasks[task_key] = task

                def _cleanup_task(t: asyncio.Task, k: str = task_key) -> None:
                    if streaming_tasks.get(k) is t:
                        streaming_tasks.pop(k, None)

                task.add_done_callback(_cleanup_task)

            elif msg_type == "auth":
                # Out-of-band JWT handshake frame from frontend WebSocket connection
                auth_token = raw.get("token") or raw.get("access_token")
                if auth_token:
                    from app.services.auth_service import verify_token_or_api_key
                    auth_res = verify_token_or_api_key(auth_token, increment_usage=False)
                    if auth_res.get("valid"):
                        await websocket.send_json({"type": "auth_ok", "user_id": auth_res.get("id") or auth_res.get("user_id")})
                    else:
                        await websocket.send_json({"type": "error", "error": "Invalid auth token in handshake"})
                else:
                    await websocket.send_json({"type": "auth_ok"})

            elif msg_type == "cancel":
                target_sid = raw.get("session_id") or raw.get("conversation_id")
                if target_sid:
                    t_key = str(target_sid)
                    target_task = streaming_tasks.pop(t_key, None)
                    if target_task and not target_task.done():
                        target_task.cancel()
                        with suppress(asyncio.CancelledError):
                            await target_task
                        await websocket.send_json({"type": "cancelled", "session_id": target_sid})
                else:
                    for t_key, target_task in list(streaming_tasks.items()):
                        streaming_tasks.pop(t_key, None)
                        if target_task and not target_task.done():
                            target_task.cancel()
                            with suppress(asyncio.CancelledError):
                                await target_task
                            cancel_evt = {"type": "cancelled"}
                            if t_key != "default":
                                cancel_evt["session_id"] = t_key
                            await websocket.send_json(cancel_evt)

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
        for target_task in list(streaming_tasks.values()):
            if target_task and not target_task.done():
                target_task.cancel()
                with suppress(asyncio.CancelledError):
                    await target_task
        streaming_tasks.clear()
