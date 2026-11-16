"""WebSocket Chat Streaming Service — LangGraph Orchestration, Citations, Context Injection & Thinking Tag Splitter."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, List, Optional, Sequence

from fastapi import WebSocket
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage

from app.agent.graph import get_compiled_graph
from app.config import settings
from app.schemas.chat import Message
from app.const import (
    INTERNAL_KEYS as _INTERNAL_KEYS,
    MAX_TOOL_OUTPUT_LEN as _MAX_TOOL_OUTPUT_LEN,
)
from app.services.langfuse_service import flush_langfuse, get_langfuse_callback_handler, is_langfuse_enabled
from app.agent.patch_langchain import apply_langchain_patches
from app.services.citation_context import (
    clear_turn_citations,
    get_turn_citations,
)

try:
    from langfuse.decorators import observe, langfuse_context
except ImportError:
    def observe(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator
    langfuse_context = None

# Ensure LangChain chat models preserve reasoning/thinking tokens
apply_langchain_patches()

logger = logging.getLogger("BE.services.chat_stream_service")


def _parse_citations_from_output(output_str: str) -> List[dict[str, Any]]:
    """Extract structured citations from search_documents output (including UUIDv7 file_id)."""
    import re

    citations: List[dict[str, Any]] = []
    if not output_str or "<passage" not in output_str:
        return citations

    xml_pattern = re.compile(r'<passage\s+([^>]*?)>([\s\S]*?)</passage>', re.IGNORECASE)
    for match in xml_pattern.finditer(output_str):
        try:
            attrs_raw = match.group(1) or ""
            content = match.group(2).strip()

            id_m = re.search(r'id=["\']?(\d+)["\']?', attrs_raw)
            p_id = int(id_m.group(1)) if id_m else (len(citations) + 1)

            file_m = re.search(r'file=["\']([^"\']+)["\']', attrs_raw)
            fname = file_m.group(1).strip() if file_m else "unknown"

            chunk_m = re.search(r'chunk=["\']?(\d+)["\']?', attrs_raw)
            chunk_id = int(chunk_m.group(1)) if chunk_m else 0

            file_id_m = re.search(r'file_id=["\']([^"\']+)["\']', attrs_raw)
            file_id = file_id_m.group(1).strip() if file_id_m else ""

            loc_m = re.search(r'loc=["\']([^"\']+)["\']', attrs_raw)
            locator = loc_m.group(1).strip() if loc_m else ""

            score_dict: dict[str, Any] = {}
            attr_pattern = re.compile(r'([a-zA-Z_0-9]+)=["\']([^"\']+)["\']')
            for attr_m in attr_pattern.finditer(attrs_raw):
                k = attr_m.group(1)
                v = attr_m.group(2)
                if k in ("file_id", "id", "file", "chunk", "loc"):
                    continue
                try:
                    score_dict[k] = float(v)
                except ValueError:
                    score_dict[k] = v

            primary_score = (
                score_dict.get("rerank")
                or score_dict.get("rrf")
                or score_dict.get("sim")
                or 1.0
            )
            try:
                numeric_score = float(primary_score)
            except (ValueError, TypeError):
                numeric_score = 1.0

            citations.append(
                {
                    "id": p_id,
                    "file_id": file_id,
                    "filename": fname,
                    "chunk_id": chunk_id,
                    "scores": score_dict,
                    "score": numeric_score,
                    "content": content[:1500],
                    "locator": locator,
                }
            )
        except Exception as e:
            logger.debug(f"Failed to parse XML citation: {e}")
            continue

    citations.sort(key=lambda c: c["id"])
    return citations


def _default_serializer(o: Any) -> Any:
    if hasattr(o, "content"):
        return getattr(o, "content")
    if hasattr(o, "model_dump") and callable(getattr(o, "model_dump")):
        return o.model_dump()
    if hasattr(o, "dict") and callable(getattr(o, "dict")):
        return o.dict()
    if hasattr(o, "update") and isinstance(getattr(o, "update"), dict):
        return getattr(o, "update")
    if hasattr(o, "__dict__"):
        return o.__dict__
    return str(o)


def safe_json_dumps(obj: Any) -> str:
    return json.dumps(obj, default=_default_serializer)


def sanitize_tool_input(tool_input: Any) -> Any:
    if isinstance(tool_input, dict):
        return {
            k: sanitize_tool_input(v) if isinstance(v, dict) else v
            for k, v in tool_input.items()
            if k not in _INTERNAL_KEYS
        }
    return tool_input


def _optimize_image_for_llm(
    img_bytes: bytes,
    mime_type: str = "image/jpeg",
    max_dim: int = 2048,
    max_bytes: int = 2 * 1024 * 1024,
) -> tuple[str, str]:
    """Downscale or recompress high-resolution images to fit LLM token & payload limits."""
    import base64
    import io

    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(img_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            w, h = img.size
            needs_downscale = max(w, h) > max_dim or len(img_bytes) > max_bytes

            if needs_downscale:
                scale = max_dim / float(max(w, h)) if max(w, h) > max_dim else 1.0
                new_w, new_h = max(1, int(w * scale)), max(1, int(h * scale))
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                resized.save(buf, format="JPEG", quality=85, optimize=True)
                opt_bytes = buf.getvalue()
                return base64.b64encode(opt_bytes).decode("utf-8"), "image/jpeg"
    except Exception as e:
        logger.debug(f"Direct image optimization skipped or failed: {e}")

    eff_mime = mime_type if mime_type and mime_type.startswith("image/") else "image/jpeg"
    return base64.b64encode(img_bytes).decode("utf-8"), eff_mime


def _prepare_multimodal_image_blocks(
    attachments: Optional[List[dict[str, Any]]],
    max_images: int = 4,
    max_dimension: int = 2048,
) -> list[dict[str, Any]]:
    """Resolve image attachments into LangChain-compatible image_url content blocks.

    Loads image bytes from MinIO/DB, auto-optimizes/downscales if high resolution (>2048px or >2MB),
    and converts to base64 data URLs.
    """
    if not attachments:
        return []

    import os
    from app.agent.tools.image_tools import _load_image_bytes_and_record
    from app.const import IMAGE_EXTENSIONS

    image_blocks: list[dict[str, Any]] = []

    for att in attachments:
        if len(image_blocks) >= max_images:
            break
        ftype = str(att.get("file_type") or "").lower()
        mtype = str(att.get("mime_type") or "").lower()
        fname = str(att.get("filename") or "").lower()
        ext = os.path.splitext(fname)[1]

        if not (ftype == "image" or mtype.startswith("image/") or ext in IMAGE_EXTENSIONS):
            continue

        ref = att.get("file_id") or att.get("minio_key") or att.get("temp_key") or ""
        if not ref:
            continue

        try:
            img_bytes, rec, mime = _load_image_bytes_and_record(str(ref))
            if not img_bytes:
                continue

            b64_data, eff_mime = _optimize_image_for_llm(
                img_bytes, mime_type=mime, max_dim=max_dimension
            )
            image_blocks.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:{eff_mime};base64,{b64_data}"
                }
            })
            logger.info(
                f"Prepared direct multimodal image block for '{ref}' ({fname}, mime={eff_mime}, "
                f"bytes={len(img_bytes)}, b64_len={len(b64_data)})"
            )
        except Exception as e:
            logger.warning(f"Could not load direct multimodal image for '{ref}': {e}")

    return image_blocks


def _strip_image_blocks_from_messages(msgs: Sequence[BaseMessage]) -> List[BaseMessage]:
    """Helper to convert multimodal messages to text-only messages if the LLM does not support vision."""
    stripped: List[BaseMessage] = []
    for m in msgs:
        if isinstance(m, HumanMessage) and isinstance(m.content, list):
            text_parts = [
                b.get("text", "")
                for b in m.content
                if isinstance(b, dict) and b.get("type") == "text"
            ]
            flattened = "\n\n".join(tp for tp in text_parts if tp).strip()
            stripped.append(HumanMessage(content=flattened or "Hãy phân tích hình ảnh này."))
        else:
            stripped.append(m)
    return stripped


def _build_attachment_context(
    attachments: Optional[List[dict[str, Any]]],
    has_direct_images: bool = False,
) -> str:
    """Build an explicit context note when files or images are attached directly in chat."""
    if not attachments:
        return ""

    att_lines = []
    has_non_image = False
    for att in attachments:
        fid = att.get("file_id") or ""
        mkey = att.get("minio_key") or att.get("temp_key") or ""
        fname = att.get("filename") or "attached_file"
        ftype = att.get("file_type") or ("image" if (att.get("mime_type") or "").startswith("image/") else "document")
        url = att.get("url") or att.get("preview_url") or (f"/api/files/{fid}/content" if fid else f"/api/files/temp/{mkey}")
        ref_str = f"file_id='{fid}' | " if fid else ""
        if ftype != "image" and fid:
            has_non_image = True
        att_lines.append(
            f"  - {ref_str}minio_key='{mkey}' | filename='{fname}' | type='{ftype}' | preview='{url}'"
        )
    doc_hint = (
        " For attached documents/code/spreadsheets/presentations, call `search_documents(query='...')` "
        "to search across all active documents in this conversation, or `get_document_chunks(file_id='<file_id>')` to read specific passages sequentially."
        if has_non_image
        else ""
    )
    if has_direct_images:
        img_hint = (
            "\nAttached image(s) for the active turn are directly embedded in your visual input for immediate inspection. "
            "You can also call `inspect_image(image_id_or_key='<file_id or minio_key>', question='...')` to perform deeper re-inspection, "
            "or call `search_similar_images(reference_image_id_or_key='<file_id or minio_key>')` to find visually similar images in the storage."
        )
    else:
        img_hint = (
            "\nYou can call `inspect_image(image_id_or_key='<file_id or minio_key>', question='...')` to directly read/analyze an attached image with Vision LLM, "
            "or call `search_similar_images(reference_image_id_or_key='<file_id or minio_key>')` to find visually similar images in the storage."
        )

    return (
        "[User Attached File(s)/Image(s) in Chat:\n"
        + "\n".join(att_lines)
        + img_hint
        + doc_hint
        + "]"
    )


def _build_daily_runtime_context(user_id: Optional[str] = None) -> str:
    """Build a compact dynamic runtime context block (current time, saved user memories, pending tasks)."""
    import datetime as dt
    from zoneinfo import ZoneInfo

    try:
        now = dt.datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
        time_str = f"{now.strftime('%Y-%m-%d %H:%M:%S')} ({now.strftime('%A')}, Asia/Ho_Chi_Minh)"
    except Exception:
        now = dt.datetime.now(dt.timezone.utc)
        time_str = f"{now.strftime('%Y-%m-%d %H:%M:%S')} (UTC)"

    parts = [f"- Current Local Time: {time_str}"]

    try:
        from app.services.memory_service import get_core_memory_prompt_block, get_pending_tasks_summary

        mem_block = get_core_memory_prompt_block(limit=10, user_id=user_id)
        if mem_block and mem_block != "No saved user memories yet.":
            parts.append(f"- Saved User Memories & Preferences:\n{mem_block}")
        tasks_block = get_pending_tasks_summary(limit=8, user_id=user_id)
        if tasks_block and tasks_block != "No pending tasks.":
            parts.append(f"- Pending Daily Tasks:\n{tasks_block}")
    except Exception as e:
        logger.debug(f"Dynamic memory/task context skipped: {e}")

    return "<daily_runtime_context>\n" + "\n".join(parts) + "\n</daily_runtime_context>"


def _build_turn_feature_directives(cfg_dict: dict[str, Any]) -> str:
    """Build dynamic instructions for active Claude Skills, Response Style, Project Instructions, and Extended Thinking."""
    blocks: List[str] = []

    project_instructions = (cfg_dict.get("project_instructions") or "").strip()
    if project_instructions:
        blocks.append(f"<project_instructions>\n{project_instructions}\n</project_instructions>")

    custom_sys = (cfg_dict.get("custom_system_instruction") or "").strip()
    if custom_sys:
        blocks.append(f"<user_custom_instructions>\n{custom_sys}\n</user_custom_instructions>")

    skill_ids = cfg_dict.get("skill_ids") or []
    if isinstance(skill_ids, list) and skill_ids:
        from app.prompts import get_skill_prompt_by_id_or_slug

        skill_prompts = []
        for sid in skill_ids:
            sk = get_skill_prompt_by_id_or_slug(str(sid))
            if sk and sk.get("system_prompt"):
                skill_prompts.append(sk["system_prompt"])
        if skill_prompts:
            blocks.append("<active_skills>\n" + "\n\n".join(skill_prompts) + "\n</active_skills>")

    response_style = (cfg_dict.get("response_style") or "").strip()
    if response_style and response_style != "normal":
        from app.services.workspace_service import get_response_style_instruction

        style_instr = get_response_style_instruction(response_style)
        if style_instr:
            blocks.append(f"<response_style>\n{style_instr}\n</response_style>")

    if cfg_dict.get("thinking_mode"):
        blocks.append(
            "<extended_thinking_mode>\n"
            "Extended Thinking is ENABLED for this turn. Before writing your final response, "
            "first think through the problem step-by-step inside `<thinking>...</thinking>` tags, "
            "then provide your clear, comprehensive final answer after `</thinking>`.\n"
            "</extended_thinking_mode>"
        )
    else:
        blocks.append(
            "<no_thinking_mode>\n"
            "Extended Thinking is DISABLED for this turn. Provide your direct, clear, and comprehensive answer immediately. "
            "Do NOT include <thinking>...</thinking> or <think>...</think> tags or preliminary chain-of-thought blocks.\n"
            "</no_thinking_mode>"
        )

    return "\n\n".join(blocks)


class ThinkingTagSplitter:
    """Stateful stream splitter that routes `<thinking>...</thinking>` and `<think>...</think>` content into thinking deltas."""

    def __init__(self) -> None:
        self.in_thinking = False
        self.current_closing_tag = ""
        self.buffer = ""

    def feed(self, text: str) -> tuple[str, str]:
        """Return (thinking_out, text_out)."""
        if not text:
            return "", ""
        self.buffer += text
        thinking_out = ""
        text_out = ""

        while self.buffer:
            if not self.in_thinking:
                idx_thinking = self.buffer.find("<thinking>")
                idx_think = self.buffer.find("<think>")
                candidates = []
                if idx_thinking != -1:
                    candidates.append((idx_thinking, "<thinking>", "</thinking>"))
                if idx_think != -1:
                    candidates.append((idx_think, "<think>", "</think>"))

                if candidates:
                    candidates.sort(key=lambda c: c[0])
                    idx, open_tag, close_tag = candidates[0]
                    text_out += self.buffer[:idx]
                    self.buffer = self.buffer[idx + len(open_tag) :]
                    self.in_thinking = True
                    self.current_closing_tag = close_tag
                else:
                    partial = 0
                    for tag in ("<thinking>", "<think>"):
                        for i in range(1, len(tag)):
                            if self.buffer.endswith(tag[:i]):
                                partial = max(partial, i)
                    if partial:
                        text_out += self.buffer[:-partial]
                        self.buffer = self.buffer[-partial:]
                    else:
                        text_out += self.buffer
                        self.buffer = ""
                    break
            else:
                close_tag = self.current_closing_tag or "</thinking>"
                idx = self.buffer.find(close_tag)
                alt_close = "</think>" if close_tag == "</thinking>" else "</thinking>"
                if idx == -1:
                    idx_alt = self.buffer.find(alt_close)
                    if idx_alt != -1:
                        idx = idx_alt
                        close_tag = alt_close

                if idx != -1:
                    thinking_out += self.buffer[:idx]
                    self.buffer = self.buffer[idx + len(close_tag) :].lstrip("\n")
                    self.in_thinking = False
                    self.current_closing_tag = ""
                else:
                    partial = 0
                    for tag in (close_tag, alt_close):
                        for i in range(1, len(tag)):
                            if self.buffer.endswith(tag[:i]):
                                partial = max(partial, i)
                    if partial:
                        thinking_out += self.buffer[:-partial]
                        self.buffer = self.buffer[-partial:]
                    else:
                        thinking_out += self.buffer
                        self.buffer = ""
                    break

        return thinking_out, text_out

    def flush(self) -> tuple[str, str]:
        if not self.buffer:
            return "", ""
        rem = self.buffer
        self.buffer = ""
        if self.in_thinking:
            return rem, ""
        return "", rem




class _SessionScopedWebSocket:
    """Wraps a WebSocket to automatically attach `session_id` to outgoing JSON frames for multiplexed chat."""

    def __init__(self, ws: Any, session_id: Optional[str]) -> None:
        self._ws = ws
        self._session_id = session_id

    async def send_json(self, data: Any, *args: Any, **kwargs: Any) -> None:
        if isinstance(data, dict) and self._session_id and "session_id" not in data:
            payload = {**data, "session_id": self._session_id}
        else:
            payload = data
        await self._ws.send_json(payload, *args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._ws, name)


@observe(name="chat_turn")
async def stream_chat_to_ws(
    websocket: WebSocket,
    messages: List[Message],
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    selected_file_ids: Optional[List[str]] = None,
    model_id: Optional[str] = None,
    thinking_mode: bool = False,
    enabled_tools: Optional[List[str]] = None,
    skill_ids: Optional[List[str]] = None,
    response_style: Optional[str] = None,
    project_id: Optional[str] = None,
    api_key: Optional[str] = None,
    custom_system_instruction: Optional[str] = None,
    temperature: Optional[float] = None,
    generate_title: Optional[bool] = None,
    thread_id: Optional[str] = None,
) -> None:
    """Orchestrate a chat turn over WebSocket: Auth validation, Cache check, Router check, and LangGraph streaming."""
    from langchain_core.messages import AIMessage, HumanMessage

    websocket = _SessionScopedWebSocket(websocket, session_id)  # type: ignore[assignment]

    effective_model_id = (model_id or "").strip() or None
    key_info: Optional[dict] = None
    if api_key and api_key.strip():
        from app.services.auth_service import verify_token_or_api_key

        key_info = verify_token_or_api_key(api_key.strip(), increment_usage=True)
        if not key_info.get("valid"):
            await websocket.send_json(
                {
                    "type": "error",
                    "error": key_info.get(
                        "error",
                        "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.",
                    ),
                }
            )
            return

        user_id = str(key_info.get("id") or user_id or "")
        allowed_models = key_info.get("allowed_models") or ["*"]
        if "*" not in allowed_models and key_info.get("role") != "admin":
            if effective_model_id and effective_model_id not in allowed_models:
                effective_model_id = (
                    key_info.get("llm_model")
                    or key_info.get("default_model")
                    or (allowed_models[0] if allowed_models else None)
                )
        if not effective_model_id:
            effective_model_id = key_info.get("llm_model") or key_info.get("default_model")
    elif user_id and str(user_id).strip():
        from app.services.auth_service import _get_user_by_id_sync

        try:
            key_info = _get_user_by_id_sync(str(user_id).strip())
        except Exception:
            key_info = None

    from app.agent.llm import is_llm_api_key_configured
    if not is_llm_api_key_configured(user_id=user_id):
        await websocket.send_json(
            {
                "type": "error",
                "error": "Bạn chưa cấu hình Nhà cung cấp LLM (Provider, API Key, Model). Vui lòng vào Cài đặt (Settings) -> mục 'Nhà cung cấp AI' để cấu hình trước khi bắt đầu chat.",
                "error_code": "LLM_NOT_CONFIGURED",
            }
        )
        return

    last_user_msg = ""
    last_attachments: Optional[List[dict[str, Any]]] = None
    for msg in reversed(messages):
        if msg.role == "user":
            last_user_msg = (msg.content or "").strip()
            last_attachments = msg.attachments
            if not selected_file_ids and msg.selected_file_ids:
                selected_file_ids = list(msg.selected_file_ids)
            break

    # 1. Enforce user tool permissions & DB tool availability
    from app.services.auth_service import list_all_tools_sync

    active_system_tools = {t["name"] for t in list_all_tools_sync(include_disabled=False)}
    user_role = key_info.get("role") or "user" if key_info else "user"
    user_allowed_tools = key_info.get("allowed_tools") or ["*"] if key_info else ["*"]

    if user_role == "admin" or "*" in user_allowed_tools:
        effective_allowed_tools = set(active_system_tools)
    else:
        effective_allowed_tools = set(user_allowed_tools).intersection(active_system_tools)

    # 1.1 Also allow user-managed MCP tools from active servers
    if user_id:
        try:
            from app.database import SessionLocal
            from app.services.mcp_service import list_user_mcp_servers_db, slugify_server_name

            with SessionLocal() as db_session:
                user_mcp_servers = list_user_mcp_servers_db(user_id=user_id, db=db_session)
                for srv in user_mcp_servers:
                    if srv.is_active:
                        srv_slug = slugify_server_name(srv.name)
                        for t in (srv.tools_cache or []):
                            if isinstance(t, dict) and t.get("name") and t.get("is_enabled", True):
                                effective_allowed_tools.add(f"mcp__{srv_slug}__{t['name']}")
                                effective_allowed_tools.add(t["name"])
        except Exception as mcp_err:
            logger.debug(f"Could not load user mcp tools for permission check: {mcp_err}")

    if enabled_tools is None:
        filtered_enabled_tools = list(effective_allowed_tools)
    else:
        filtered_enabled_tools = [t for t in enabled_tools if t in effective_allowed_tools]
    enabled_tools = filtered_enabled_tools

    # 2. Enforce user skill permissions
    user_allowed_skills = key_info.get("allowed_skills") or ["*"] if key_info else ["*"]
    if skill_ids and user_role != "admin" and "*" not in user_allowed_skills:
        allowed_skill_set = set(user_allowed_skills)
        skill_ids = [
            s for s in skill_ids
            if s in allowed_skill_set or str(s).removeprefix("builtin:") in allowed_skill_set
        ]

    project_instructions = ""
    if project_id and project_id.strip():
        from app.services.workspace_service import get_project_by_id_sync

        proj = get_project_by_id_sync(project_id.strip(), user_id=user_id)
        if proj:
            project_instructions = proj.get("custom_instructions") or ""
            proj_files = proj.get("file_ids") or []
            if proj_files and not selected_file_ids:
                selected_file_ids = list(proj_files)

    effective_thread_id = (thread_id or session_id or "").strip() or None
    thread_file_ids: List[str] = []
    try:
        from app.services.auth_service import is_db_online
        if is_db_online():
            from app.services.thread_file_service import resolve_turn_file_scope
            selected_file_ids, thread_file_ids, filtered_attachments = resolve_turn_file_scope(
                selected_file_ids=selected_file_ids,
                last_attachments=last_attachments,
                thread_id=effective_thread_id,
                user_id=user_id,
            )
            if last_attachments is not None:
                last_attachments = filtered_attachments
        else:
            merged_fallback: List[str] = list(selected_file_ids or [])
            if last_attachments:
                for att in last_attachments:
                    if isinstance(att, dict):
                        att_fid = str(att.get("file_id") or "").strip()
                        if att_fid and att_fid not in merged_fallback:
                            merged_fallback.append(att_fid)
            selected_file_ids = merged_fallback
    except Exception as tf_err:
        logger.debug(f"Fallback turn file scope resolution for thread={effective_thread_id}: {tf_err}")
        merged_fallback = list(selected_file_ids or [])
        if last_attachments:
            for att in last_attachments:
                if isinstance(att, dict):
                    att_fid = str(att.get("file_id") or "").strip()
                    if att_fid and att_fid not in merged_fallback:
                        merged_fallback.append(att_fid)
        selected_file_ids = merged_fallback

    turn_cfg_dict: dict[str, Any] = {
        "user_id": user_id,
        "selected_file_ids": selected_file_ids or [],
        "strict_empty_file_scope": settings.strict_empty_file_scope,
        "model_id": effective_model_id,
        "thinking_mode": bool(thinking_mode),
        "enabled_tools": enabled_tools,
        "skill_ids": skill_ids or [],
        "response_style": response_style or "normal",
        "project_id": project_id,
        "project_instructions": project_instructions,
        "custom_system_instruction": custom_system_instruction,
        "thread_id": effective_thread_id,
        "thread_file_ids": thread_file_ids,
    }
    has_custom_turn_features = bool(
        thinking_mode
        or skill_ids
        or (response_style and response_style != "normal")
        or project_instructions
        or custom_system_instruction
    )

    lf_meta: dict[str, Any] = {
        "num_messages": len(messages),
        "selected_file_ids": selected_file_ids or [],
    }
    if effective_model_id:
        lf_meta["model_id"] = effective_model_id
    if thinking_mode:
        lf_meta["thinking_mode"] = True
    if skill_ids:
        lf_meta["skill_ids"] = skill_ids
    if response_style and response_style != "normal":
        lf_meta["response_style"] = response_style

    langfuse_handler = get_langfuse_callback_handler(
        session_id=session_id,
        user_id=user_id,
        tags=["chat_stream"],
        metadata=lf_meta,
    )
    callbacks = [langfuse_handler] if langfuse_handler else []

    if langfuse_context and is_langfuse_enabled():
        try:
            last_user_query = last_user_msg or (messages[-1].content if messages else "")
            tags_list = ["chat_stream"]
            if effective_model_id:
                tags_list.append(effective_model_id)
            langfuse_context.update_current_trace(
                name="chat_turn",
                session_id=session_id,
                user_id=user_id or "anonymous",
                input=last_user_query,
                tags=tags_list,
                metadata=lf_meta,
            )
        except Exception as lfe:
            logger.debug(f"Langfuse trace init skipped: {lfe}")

    try:
        user_msg_count = sum(1 for m in messages if m.role == "user")
        should_generate_title = (
            bool(generate_title)
            if generate_title is not None
            else (user_msg_count == 1 and bool(session_id))
        )

        async def _emit_auto_title(assistant_reply: str) -> None:
            if not should_generate_title or not last_user_msg:
                return
            try:
                from app.services.workspace_service import generate_conversation_title_async

                title = await generate_conversation_title_async(
                    [
                        {"role": "user", "content": last_user_msg},
                        {"role": "assistant", "content": assistant_reply[:400]},
                    ],
                    model_id=effective_model_id,
                    user_id=user_id,
                )
                if title:
                    await websocket.send_json(
                        {
                            "type": "title_generated",
                            "session_id": session_id,
                            "title": title,
                        }
                    )
            except Exception as te:
                logger.debug(f"Auto title generation skipped: {te}")

        has_scoped_context = bool(
            selected_file_ids
            or last_attachments
            or settings.strict_empty_file_scope
            or has_custom_turn_features
        )
        _dynamic_daily_keywords = (
            "nhớ", "memory", "memories", "task", "todo", "nhắc", "lịch",
            "thời tiết", "weather", "mấy giờ", "hôm nay", "briefing",
            "http://", "https://", "youtube", "youtu.be",
        )
        is_dynamic_daily_query = any(kw in last_user_msg.lower() for kw in _dynamic_daily_keywords)

        # 1. Semantic Cache Lookup
        if last_user_msg and not has_scoped_context and not is_dynamic_daily_query:
            try:
                from app.services.cache_service import get_cache_service

                cached_result = await get_cache_service().get(last_user_msg)
                if cached_result:
                    logger.info(f"Serving query from semantic cache (similarity={cached_result.get('similarity')})")
                    if cached_result.get("citations"):
                        await websocket.send_json(
                            {
                                "type": "citations",
                                "citations": cached_result["citations"],
                            }
                        )
                    await websocket.send_json(
                        {
                            "type": "text_delta",
                            "text": cached_result["response"],
                            "content": cached_result["response"],
                        }
                    )
                    if langfuse_context and is_langfuse_enabled():
                        try:
                            langfuse_context.update_current_trace(
                                output=cached_result["response"],
                                metadata={"served_from_cache": True},
                            )
                        except Exception:
                            pass
                    await _emit_auto_title(cached_result["response"])
                    await websocket.send_json({"type": "done"})
                    return
            except Exception as e:
                logger.debug(f"Semantic cache lookup skipped: {e}")

        # 2. Dynamic Query Routing
        if last_user_msg and not selected_file_ids and not last_attachments and not settings.strict_empty_file_scope:
            accumulated_direct = ""
            try:
                from langchain_core.messages import SystemMessage
                from app.agent.context_optimizer import sanitize_and_normalize_messages
                from app.agent.llm import get_llm_for_model
                from app.prompts import load_prompt
                from app.services.registry import get_services
                from app.services.router_service import get_router_service

                route_res = get_router_service().route(last_user_msg)
                if route_res.route == "direct":
                    logger.info(f"Direct conversation route selected ({route_res.reason}) for: '{last_user_msg[:50]}'")
                    llm = get_llm_for_model(
                        model_id=effective_model_id,
                        temperature=temperature,
                        user_id=user_id,
                        thinking_mode=thinking_mode,
                    )
                    direct_msgs = sanitize_and_normalize_messages(messages)
                    if not direct_msgs:
                        direct_msgs = [HumanMessage(content=last_user_msg)]
                    feature_dir = _build_turn_feature_directives(turn_cfg_dict)
                    sys_content = f"{load_prompt('coordinator_system.md')}\n\n{_build_daily_runtime_context(user_id=user_id)}"
                    if feature_dir:
                        sys_content = f"{sys_content}\n\n{feature_dir}"
                    direct_msgs = [SystemMessage(content=sys_content)] + direct_msgs

                    direct_cfg = {"callbacks": callbacks} if callbacks else None
                    direct_splitter = ThinkingTagSplitter()
                    async for chunk in llm.astream(direct_msgs, config=direct_cfg):
                        raw_c = getattr(chunk, "content", "")
                        chunk_text = ""
                        chunk_thinking = ""
                        if isinstance(raw_c, str):
                            chunk_text = raw_c
                        elif isinstance(raw_c, list):
                            for p in raw_c:
                                if isinstance(p, dict):
                                    if p.get("type") in ("thinking", "thought") and (p.get("thinking") or p.get("thought")):
                                        chunk_thinking += str(p.get("thinking") or p.get("thought") or "")
                                    elif p.get("thinking"):
                                        chunk_thinking += str(p["thinking"])
                                    elif p.get("thought"):
                                        chunk_thinking += str(p["thought"])
                                    elif p.get("type") == "text" and p.get("text"):
                                        chunk_text += str(p["text"])
                                    elif "text" in p and isinstance(p["text"], str):
                                        chunk_text += str(p["text"])
                                elif hasattr(p, "thought") and getattr(p, "thought"):
                                    chunk_thinking += str(getattr(p, "thought"))
                                elif hasattr(p, "text") and getattr(p, "text"):
                                    chunk_text += str(getattr(p, "text"))
                                else:
                                    chunk_text += str(p)
                        add_kw = getattr(chunk, "additional_kwargs", {}) or {}
                        r_content = (
                            add_kw.get("reasoning_content")
                            or add_kw.get("reasoning")
                            or add_kw.get("thinking")
                            or add_kw.get("thought")
                        )
                        if not r_content:
                            resp_meta = getattr(chunk, "response_metadata", {}) or {}
                            if isinstance(resp_meta, dict):
                                r_content = (
                                    resp_meta.get("reasoning_content")
                                    or resp_meta.get("reasoning")
                                    or resp_meta.get("thinking")
                                    or resp_meta.get("thought")
                                )
                        if r_content and isinstance(r_content, str):
                            chunk_thinking += r_content

                        if chunk_thinking and thinking_mode:
                            t_payload: dict[str, Any] = {"type": "thinking_delta", "content": chunk_thinking}
                            if session_id:
                                t_payload["session_id"] = session_id
                            await websocket.send_json(t_payload)
                        if chunk_text:
                            t_out, txt_out = direct_splitter.feed(chunk_text)
                            if t_out and thinking_mode:
                                t_payload = {"type": "thinking_delta", "content": t_out}
                                if session_id:
                                    t_payload["session_id"] = session_id
                                await websocket.send_json(t_payload)
                            if txt_out:
                                accumulated_direct += txt_out
                                txt_payload: dict[str, Any] = {
                                    "type": "text_delta",
                                    "text": txt_out,
                                    "content": txt_out,
                                }
                                if session_id:
                                    txt_payload["session_id"] = session_id
                                await websocket.send_json(txt_payload)

                    rem_think, rem_txt = direct_splitter.flush()
                    if rem_think and thinking_mode:
                        t_payload = {"type": "thinking_delta", "content": rem_think}
                        if session_id:
                            t_payload["session_id"] = session_id
                        await websocket.send_json(t_payload)
                    if rem_txt:
                        accumulated_direct += rem_txt
                        txt_payload = {"type": "text_delta", "text": rem_txt, "content": rem_txt}
                        if session_id:
                            txt_payload["session_id"] = session_id
                        await websocket.send_json(txt_payload)

                    if langfuse_context and is_langfuse_enabled():
                        try:
                            langfuse_context.update_current_trace(
                                output=accumulated_direct,
                                metadata={"route": "direct"},
                            )
                        except Exception:
                            pass

                    await _emit_auto_title(accumulated_direct)
                    done_payload = {"type": "done", "model_used": effective_model_id or ""}
                    if session_id:
                        done_payload["session_id"] = session_id
                    await websocket.send_json(done_payload)
                    return
            except Exception as e:
                if accumulated_direct:
                    logger.error(f"Error during direct routing stream after emitting tokens: {e}", exc_info=True)
                    await websocket.send_json({"type": "error", "error": f"Error during direct conversation: {str(e)}"})
                    return
                logger.warning(f"Direct routing fallback to agent graph: {e}")

        from app.agent.context_optimizer import trim_chat_history

        direct_image_blocks = await asyncio.to_thread(_prepare_multimodal_image_blocks, last_attachments)
        attachment_note = _build_attachment_context(
            last_attachments, has_direct_images=bool(direct_image_blocks)
        )

        raw_formatted = []
        for idx, msg in enumerate(messages):
            # Skip messages explicitly marked with error or failed status
            is_err = bool(
                getattr(msg, "error", False)
                or getattr(msg, "errorMessage", None)
                or getattr(msg, "error_message", None)
                or getattr(msg, "status", None) == "failed"
            )
            if is_err:
                continue

            if msg.role == "user":
                content_str = msg.content or ""
                is_active_turn = (idx == len(messages) - 1)
                if is_active_turn:
                    if attachment_note:
                        content_str = f"{content_str}\n\n{attachment_note}".strip()
                    if direct_image_blocks:
                        multimodal_content: list[dict[str, Any]] = [
                            {"type": "text", "text": content_str or "Hãy phân tích hình ảnh này."}
                        ]
                        multimodal_content.extend(direct_image_blocks)
                        raw_formatted.append(HumanMessage(content=multimodal_content))
                    else:
                        raw_formatted.append(HumanMessage(content=content_str))
                else:
                    raw_formatted.append(HumanMessage(content=content_str))
            else:
                raw_formatted.append(AIMessage(content=msg.content or ""))

        formatted_messages = trim_chat_history(raw_formatted, max_messages=12, include_system=True)

        if not formatted_messages:
            logger.warning("No valid messages found after sanitization; creating fallback message")
            content_with_attachment = last_user_msg or "Hello"
            if attachment_note:
                content_with_attachment = f"{content_with_attachment}\n\n{attachment_note}".strip()
            if direct_image_blocks:
                fallback_mm: list[dict[str, Any]] = [
                    {"type": "text", "text": content_with_attachment}
                ]
                fallback_mm.extend(direct_image_blocks)
                formatted_messages = [HumanMessage(content=fallback_mm)]
            else:
                formatted_messages = [HumanMessage(content=content_with_attachment)]

        if len(raw_formatted) != len(formatted_messages):
            logger.info(
                f"Context Optimizer: Trimmed chat history from {len(raw_formatted)} to {len(formatted_messages)} messages"
            )

        logger.info(
            f"Invoking compiled agent graph with {len(formatted_messages)} messages "
            f"(model={effective_model_id or '(user-configured)'}, selected_file_ids={selected_file_ids}, "
            f"attachments={len(last_attachments or [])}, thinking={thinking_mode})"
        )

        accumulated_agent_text = ""
        accumulated_citations: List[dict[str, Any]] = []
        clear_turn_citations()
        agent_splitter = ThinkingTagSplitter()

        # Dynamic Tool Pruning via Gemini Decisions API (Zero output tokens, intent-based pre-filtering)
        if last_user_msg and enabled_tools and len(enabled_tools) > 4:
            try:
                from app.services.decision_service import aprune_tools_for_query

                pruned_tools = await aprune_tools_for_query(
                    user_message=last_user_msg,
                    available_tools=enabled_tools,
                    user_id=user_id,
                    has_attached_files=bool(selected_file_ids or last_attachments),
                )
                if pruned_tools:
                    enabled_tools = pruned_tools
            except Exception as prune_err:
                logger.debug(f"Dynamic tool pruning skipped: {prune_err}")

        agent_config: dict[str, Any] = {
            "recursion_limit": settings.recursion_limit,
            "callbacks": callbacks,
            "configurable": turn_cfg_dict,
            "metadata": {
                "session_id": session_id,
                "agent_role": "coordinator",
                "selected_file_ids": selected_file_ids or [],
                "model_id": effective_model_id or "",
            },
            "run_name": "MainAgent",
        }

        active_graph = get_compiled_graph(
            model_id=effective_model_id,
            temperature=temperature,
            enabled_tools=enabled_tools,
            user_id=user_id,
            thinking_mode=thinking_mode,
        )

        async def _consume_agent_events(input_messages: List[BaseMessage]) -> None:
            nonlocal accumulated_agent_text, accumulated_citations
            async for event in active_graph.astream_events(
                {"messages": input_messages},
                config=agent_config,
                version="v2",
            ):
                kind = event.get("event")

                if kind == "on_chat_model_stream":
                    node = event.get("metadata", {}).get("langgraph_node")
                    if node == "agent":
                        chunk = event["data"].get("chunk")
                        if chunk:
                            tool_chunks = getattr(chunk, "tool_call_chunks", None)
                            if tool_chunks:
                                for tc in tool_chunks:
                                    tc_index = tc.get("index", 0) if isinstance(tc, dict) else getattr(tc, "index", 0)
                                    tc_name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
                                    tc_args = tc.get("args") if isinstance(tc, dict) else getattr(tc, "args", "")
                                    tc_id = tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", None)

                                    payload: dict[str, Any] = {
                                        "type": "tool_call_delta",
                                        "index": tc_index,
                                    }
                                    if tc_name:
                                        payload["name"] = tc_name
                                    if tc_id:
                                        payload["id"] = tc_id
                                    if tc_args:
                                        payload["args"] = tc_args

                                    await websocket.send_json(payload)

                            raw_content = getattr(chunk, "content", None)
                            extracted_text = ""
                            extracted_thinking = ""
                            if isinstance(raw_content, str):
                                extracted_text = raw_content
                            elif isinstance(raw_content, list):
                                text_parts = []
                                thinking_parts = []
                                for part in raw_content:
                                    if isinstance(part, str):
                                        text_parts.append(part)
                                    elif isinstance(part, dict):
                                        if part.get("type") in ("thinking", "thought") and (part.get("thinking") or part.get("thought")):
                                            thinking_parts.append(str(part.get("thinking") or part.get("thought") or ""))
                                        elif part.get("thinking"):
                                            thinking_parts.append(str(part["thinking"]))
                                        elif part.get("thought"):
                                            thinking_parts.append(str(part["thought"]))
                                        elif part.get("type") == "text" and part.get("text"):
                                            text_parts.append(part["text"])
                                        elif "text" in part and isinstance(part["text"], str):
                                            text_parts.append(part["text"])
                                    elif hasattr(part, "thought") and getattr(part, "thought"):
                                        thinking_parts.append(str(getattr(part, "thought")))
                                    elif hasattr(part, "text") and getattr(part, "text"):
                                        text_parts.append(str(getattr(part, "text")))
                                    else:
                                        text_parts.append(str(part))
                                extracted_text = "".join(text_parts)
                                extracted_thinking = "".join(thinking_parts)

                            additional_kwargs = getattr(chunk, "additional_kwargs", {}) or {}
                            reasoning_content = (
                                additional_kwargs.get("reasoning_content")
                                or additional_kwargs.get("reasoning")
                                or additional_kwargs.get("thinking")
                                or additional_kwargs.get("thought")
                            )
                            if not reasoning_content:
                                resp_meta = getattr(chunk, "response_metadata", {}) or {}
                                if isinstance(resp_meta, dict):
                                    reasoning_content = (
                                        resp_meta.get("reasoning_content")
                                        or resp_meta.get("reasoning")
                                        or resp_meta.get("thinking")
                                        or resp_meta.get("thought")
                                    )
                            if reasoning_content and isinstance(reasoning_content, str):
                                extracted_thinking += reasoning_content

                            if extracted_thinking and thinking_mode:
                                t_payload = {"type": "thinking_delta", "content": extracted_thinking}
                                if session_id:
                                    t_payload["session_id"] = session_id
                                await websocket.send_json(t_payload)

                            if extracted_text:
                                t_out, txt_out = agent_splitter.feed(extracted_text)
                                if t_out and thinking_mode:
                                    t_payload = {"type": "thinking_delta", "content": t_out}
                                    if session_id:
                                        t_payload["session_id"] = session_id
                                    await websocket.send_json(t_payload)
                                if txt_out:
                                    accumulated_agent_text += txt_out
                                    txt_payload = {"type": "text_delta", "text": txt_out, "content": txt_out}
                                    if session_id:
                                        txt_payload["session_id"] = session_id
                                    await websocket.send_json(txt_payload)

                elif kind == "on_tool_start":
                    tool_name = event.get("name")
                    tool_run_id = event.get("run_id")
                    tool_input = event.get("data", {}).get("input")

                    payload = {
                        "type": "tool_call_executing",
                        "name": tool_name,
                        "id": tool_run_id,
                        "input": sanitize_tool_input(tool_input),
                    }
                    await websocket.send_json(payload)

                elif kind == "on_tool_end":
                    tool_name = event.get("name")
                    tool_run_id = event.get("run_id")
                    raw_output = event.get("data", {}).get("output")

                    output_str = ""
                    if raw_output is not None:
                        content = getattr(raw_output, "content", None)
                        if content is not None:
                            output_str = str(content)
                        elif isinstance(raw_output, str):
                            output_str = raw_output
                        else:
                            output_str = safe_json_dumps(raw_output)

                    if tool_name == "search_documents" or "<passage" in output_str:
                        # 1. Prefer structured citations from tool / MCP _meta context (scores preserved out-of-prompt)
                        turn_cits = get_turn_citations()
                        if turn_cits:
                            parsed_cits = turn_cits
                            clear_turn_citations()
                        else:
                            # Fallback parser if legacy XML attributes contain scores
                            parsed_cits = _parse_citations_from_output(output_str)

                        if parsed_cits:
                            accumulated_citations.extend(parsed_cits)
                            await websocket.send_json(
                                {
                                    "type": "citations",
                                    "citations": parsed_cits,
                                }
                            )

                    if len(output_str) > _MAX_TOOL_OUTPUT_LEN:
                        output_str = output_str[:_MAX_TOOL_OUTPUT_LEN] + "... (truncated)"

                    payload = {
                        "type": "tool_call_end",
                        "name": tool_name,
                        "id": tool_run_id,
                        "status": "completed",
                        "output": output_str,
                    }
                    await websocket.send_json(payload)

                elif kind == "on_chain_end" and event.get("name") == "respond_unsafe":
                    output = event.get("data", {}).get("output", {})
                    msgs = output.get("messages", [])
                    for msg in msgs:
                        content = getattr(msg, "content", None) or (msg if isinstance(msg, str) else "")
                        if content:
                            accumulated_agent_text += content
                            await websocket.send_json({"type": "text_delta", "text": content, "content": content})

        try:
            await _consume_agent_events(formatted_messages)
        except Exception as graph_err:
            err_str = str(graph_err).lower()
            is_vision_err = any(
                kw in err_str
                for kw in ("image", "multimodal", "vision", "image_url", "does not support", "badrequest")
            )
            if direct_image_blocks and not accumulated_agent_text and is_vision_err:
                logger.warning(
                    f"Direct multimodal vision stream failed ({graph_err}). "
                    "Seamlessly falling back to text-only mode with inspect_image tool..."
                )
                text_only_messages = _strip_image_blocks_from_messages(formatted_messages)
                await _consume_agent_events(text_only_messages)
            else:
                raise

        rem_think, rem_txt = agent_splitter.flush()
        if rem_think and thinking_mode:
            t_payload = {"type": "thinking_delta", "content": rem_think}
            if session_id:
                t_payload["session_id"] = session_id
            await websocket.send_json(t_payload)
        if rem_txt:
            accumulated_agent_text += rem_txt
            txt_payload = {"type": "text_delta", "text": rem_txt, "content": rem_txt}
            if session_id:
                txt_payload["session_id"] = session_id
            await websocket.send_json(txt_payload)

        if langfuse_context and is_langfuse_enabled():
            try:
                langfuse_context.update_current_trace(
                    output=accumulated_agent_text,
                    metadata={"route": "agent_graph", "num_citations": len(accumulated_citations)},
                )
            except Exception:
                pass

        await _emit_auto_title(accumulated_agent_text)
        done_payload: dict[str, Any] = {"type": "done", "model_used": effective_model_id or ""}
        if session_id:
            done_payload["session_id"] = session_id
        await websocket.send_json(done_payload)
        logger.info("Agent response stream completed successfully.")

        # Background: Auto-detect and persist long-term user memories via Gemini Decisions API
        if last_user_msg and user_id:
            async def _auto_save_memory_bg():
                try:
                    from app.services.decision_service import adetect_and_extract_memory
                    from app.services.memory_service import save_user_memory

                    mem_info = await adetect_and_extract_memory(
                        user_message=last_user_msg, user_id=user_id
                    )
                    if mem_info and mem_info.get("should_save"):
                        saved = save_user_memory(
                            content=mem_info["content"],
                            category=mem_info.get("category", "fact"),
                            importance=mem_info.get("importance", 3),
                            user_id=user_id,
                        )
                        logger.info(
                            f"Auto Memory: Persisted user memory ID={saved.get('id')} "
                            f"(category={saved.get('category')}) via Gemini Decisions API"
                        )
                except Exception as mem_err:
                    logger.debug(f"Auto memory extraction background task skipped: {mem_err}")

            asyncio.create_task(_auto_save_memory_bg())

        if last_user_msg and accumulated_agent_text and not has_scoped_context and not is_dynamic_daily_query:
            try:
                from app.services.cache_service import get_cache_service

                await get_cache_service().set(
                    query=last_user_msg,
                    response=accumulated_agent_text,
                    citations=accumulated_citations if accumulated_citations else None,
                )
            except Exception as ce:
                logger.debug(f"Failed to populate semantic cache: {ce}")

    except asyncio.CancelledError:
        current_task = asyncio.current_task()
        is_superseded = getattr(current_task, "_superseded", False) if current_task else False
        if not is_superseded:
            try:
                cancel_payload: dict[str, Any] = {"type": "cancelled"}
                if session_id:
                    cancel_payload["session_id"] = session_id
                await websocket.send_json(cancel_payload)
            except Exception:
                pass
        raise

    except Exception as e:
        logger.error(f"Error during agent execution stream: {e}", exc_info=True)
        if langfuse_context and is_langfuse_enabled():
            try:
                langfuse_context.update_current_trace(
                    output=f"Error: {str(e)}",
                    metadata={"error": str(e), "status": "failed"},
                )
            except Exception:
                pass
        try:
            err_payload: dict[str, Any] = {"type": "error", "error": str(e)}
            if session_id:
                err_payload["session_id"] = session_id
            await websocket.send_json(err_payload)
        except Exception:
            pass
    finally:
        if langfuse_handler:
            flush_langfuse(langfuse_handler)


