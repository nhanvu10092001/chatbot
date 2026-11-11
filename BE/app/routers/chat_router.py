"""FastAPI router for WebSocket-based chat streaming (`/ws/chat`)."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import io
import logging
import mimetypes
import os
import re
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app.auth.dependencies import get_current_user
from app.auth.security import create_access_token
from app.schemas.chat import Message
from app.services.auth_service import resolve_user_from_refresh_cookie
from app.agent.tools.sandbox_tools import get_sandbox_base_dir, _resolve_sandbox_path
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


@router.get("/api/chat/sandbox/files")
async def list_sandbox_files(
    thread_id: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List all workspace files generated inside the user's isolated sandbox."""
    user_id = str(current_user.get("id") or current_user.get("user_id") or "").strip()
    safe_uid = re.sub(r"[^a-zA-Z0-9_\-]", "_", user_id)[:64]
    base = get_sandbox_base_dir()

    search_dirs: list[Path] = [(base / f"user_{safe_uid}").resolve()]
    if thread_id and str(thread_id).strip():
        safe_tid = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(thread_id).strip())[:64]
        tid_dir = (base / f"session_{safe_tid}").resolve()
        if tid_dir.exists() and tid_dir not in search_dirs:
            search_dirs.append(tid_dir)

    results: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    for s_dir in search_dirs:
        if not s_dir.exists() or not s_dir.is_dir():
            continue
        for item in sorted(s_dir.rglob("*")):
            if item.is_file() and not item.is_symlink():
                rel = item.relative_to(s_dir).as_posix()
                if rel.startswith("_sandbox_runner") or "/__pycache__/" in f"/{rel}":
                    continue
                if rel in seen_paths:
                    continue
                seen_paths.add(rel)
                try:
                    stat_res = item.stat()
                    results.append({
                        "file_path": rel,
                        "filename": item.name,
                        "size": stat_res.st_size,
                        "modified_at": stat_res.st_mtime,
                        "extension": item.suffix.lstrip(".").lower(),
                        "download_url": f"/api/chat/sandbox/download?file_path={urllib.parse.quote(rel)}",
                    })
                except OSError:
                    continue

    return {"files": results, "count": len(results)}


@router.get("/api/chat/sandbox/download")
async def download_sandbox_file(
    file_path: str = Query(..., description="Relative path of file inside sandbox"),
    thread_id: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> FileResponse:
    """Download a file generated inside the user's isolated sandbox."""
    user_id = str(current_user.get("id") or current_user.get("user_id") or "").strip()
    safe_uid = re.sub(r"[^a-zA-Z0-9_\-]", "_", user_id)[:64]
    base = get_sandbox_base_dir()

    candidate_dirs: list[Path] = [(base / f"user_{safe_uid}").resolve()]
    if thread_id and str(thread_id).strip():
        safe_tid = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(thread_id).strip())[:64]
        candidate_dirs.append((base / f"session_{safe_tid}").resolve())

    target_file: Optional[Path] = None
    for s_dir in candidate_dirs:
        if not s_dir.exists():
            continue
        try:
            p, _ = _resolve_sandbox_path(file_path, s_dir)
            if p.exists() and p.is_file():
                target_file = p
                break
        except (PermissionError, ValueError):
            continue

    if not target_file:
        raise HTTPException(status_code=404, detail=f"File '{file_path}' not found in sandbox.")

    mime_type, _ = mimetypes.guess_type(target_file.name)
    safe_filename = target_file.name.replace('"', '\\"')
    return FileResponse(
        path=str(target_file),
        filename=target_file.name,
        media_type=mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
    )


@router.get("/api/chat/sandbox/file-content")
async def get_sandbox_file_content(
    file_path: str = Query(..., description="Relative path of file inside sandbox"),
    thread_id: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Retrieve raw text content of a sandbox file for previewing in artifacts."""
    user_id = str(current_user.get("id") or current_user.get("user_id") or "").strip()
    safe_uid = re.sub(r"[^a-zA-Z0-9_\-]", "_", user_id)[:64]
    base = get_sandbox_base_dir()

    candidate_dirs: list[Path] = [(base / f"user_{safe_uid}").resolve()]
    if thread_id and str(thread_id).strip():
        safe_tid = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(thread_id).strip())[:64]
        candidate_dirs.append((base / f"session_{safe_tid}").resolve())

    target_file: Optional[Path] = None
    target_rel: Optional[str] = None
    for s_dir in candidate_dirs:
        if not s_dir.exists():
            continue
        try:
            p, r = _resolve_sandbox_path(file_path, s_dir)
            if p.exists() and p.is_file():
                target_file = p
                target_rel = r
                break
        except (PermissionError, ValueError):
            continue

    if not target_file:
        raise HTTPException(status_code=404, detail=f"File '{file_path}' not found in sandbox.")

    try:
        content = target_file.read_text(encoding="utf-8", errors="replace")
        stat_res = target_file.stat()
        return {
            "file_path": target_rel,
            "filename": target_file.name,
            "content": content,
            "size": stat_res.st_size,
            "modified_at": stat_res.st_mtime,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read sandbox file: {exc}")


@router.get("/api/chat/sandbox/download-zip")
async def download_sandbox_zip(
    thread_id: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Package and download all files generated in the user's sandbox as a ZIP archive."""
    user_id = str(current_user.get("id") or current_user.get("user_id") or "").strip()
    safe_uid = re.sub(r"[^a-zA-Z0-9_\-]", "_", user_id)[:64]
    base = get_sandbox_base_dir()

    candidate_dirs: list[Path] = [(base / f"user_{safe_uid}").resolve()]
    if thread_id and str(thread_id).strip():
        safe_tid = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(thread_id).strip())[:64]
        candidate_dirs.append((base / f"session_{safe_tid}").resolve())

    files_to_pack: dict[str, Path] = {}
    for s_dir in candidate_dirs:
        if not s_dir.exists() or not s_dir.is_dir():
            continue
        for item in sorted(s_dir.rglob("*")):
            if item.is_file() and not item.is_symlink():
                rel = item.relative_to(s_dir).as_posix()
                if rel.startswith("_sandbox_runner") or "/__pycache__/" in f"/{rel}":
                    continue
                if rel not in files_to_pack:
                    files_to_pack[rel] = item

    if not files_to_pack:
        raise HTTPException(status_code=404, detail="No files found in sandbox workspace to download.")

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, fpath in files_to_pack.items():
            zf.write(fpath, arcname=arcname)

    zip_bytes = zip_buffer.getvalue()
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="workspace-artifacts.zip"'},
    )

