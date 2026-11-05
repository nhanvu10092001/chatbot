"""FastAPI router for WebSocket-based chat streaming with server-side cancellation, UUIDv7 file scoping, and multimodal image attachments."""

import asyncio
import json
import logging
from contextlib import suppress
from typing import Any, List, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.agent.graph import get_compiled_graph
from app.config import settings
from app.schemas.chat import Message
from app.services.langfuse_service import flush_langfuse, get_langfuse_callback_handler

logger = logging.getLogger("BE.routers.chat_router")

router = APIRouter()

_INTERNAL_KEYS = frozenset(("state", "config", "store", "callbacks", "run_manager", "runtime", "messages"))

_MAX_TOOL_OUTPUT_LEN = 10000


def _parse_citations_from_output(output_str: str) -> List[dict[str, Any]]:
    """Extract structured citations from search_documents output (including UUIDv7 file_id)."""
    import re
    citations: List[dict[str, Any]] = []

    # 1. Parse XML tags: <passage id="1" file="..." chunk="0" file_id="..." ...>content</passage>
    xml_pattern = re.compile(
        r'<passage\s+id=[\"\'](\d+)[\"\']\s+file=[\"\']([^\"\']+)[\"\']\s+chunk=[\"\'](\d+)[\"\']([^>]*)>([\s\S]*?)</passage>'
    )
    for match in xml_pattern.finditer(output_str):
        try:
            p_id = int(match.group(1))
            fname = match.group(2).strip()
            chunk_id = int(match.group(3))
            attrs_raw = match.group(4) or ""
            content = match.group(5).strip()

            score_dict: dict[str, Any] = {}
            file_id = ""
            attr_pattern = re.compile(r'(\w+)=[\"\']([^\"\']+)[\"\']')
            for attr_m in attr_pattern.finditer(attrs_raw):
                k = attr_m.group(1)
                v = attr_m.group(2)
                if k == "file_id":
                    file_id = v
                    continue
                try:
                    score_dict[k] = float(v)
                except ValueError:
                    score_dict[k] = v

            primary_score = score_dict.get("rerank") or score_dict.get("rrf") or score_dict.get("sim") or 1.0
            citations.append({
                "id": p_id,
                "file_id": file_id,
                "filename": fname,
                "chunk_id": chunk_id,
                "scores": score_dict,
                "score": float(primary_score) if isinstance(primary_score, (int, float)) else 1.0,
                "content": content[:1200],
            })
        except Exception as e:
            logger.debug(f"Failed to parse XML citation: {e}")
            continue

    if citations:
        citations.sort(key=lambda c: c["id"])
        return citations

    # 2. Legacy fallback: [Passage X | File: ... | Chunk #Y]
    legacy_pattern = re.compile(
        r"\[Passage\s+(\d+)\s+\|\s+File:\s+([^\|]+?)\s+\|\s+Chunk\s+#(\d+)(?:\s+\|\s+([^\]]+))?\]\n([\s\S]*?)(?=(?:\n\n---\n\n\[Passage|\Z))"
    )
    for match in legacy_pattern.finditer(output_str):
        try:
            p_id = int(match.group(1))
            fname = match.group(2).strip()
            chunk_id = int(match.group(3))
            scores_raw = match.group(4) or ""
            content = match.group(5).strip()

            score_dict = {}
            for part in scores_raw.split("|"):
                if "=" in part:
                    k, v = part.strip().split("=", 1)
                    try:
                        score_dict[k.strip()] = float(v.strip())
                    except ValueError:
                        score_dict[k.strip()] = v.strip()

            primary_score = score_dict.get("rerank") or score_dict.get("rrf") or score_dict.get("sim") or 1.0
            citations.append({
                "id": p_id,
                "file_id": "",
                "filename": fname,
                "chunk_id": chunk_id,
                "scores": score_dict,
                "score": float(primary_score) if isinstance(primary_score, (int, float)) else 1.0,
                "content": content[:1200],
            })
        except Exception as e:
            logger.debug(f"Failed to parse legacy citation: {e}")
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


def _build_attachment_context(
    attachments: Optional[List[dict[str, Any]]],
) -> str:
    """Build an explicit context note when ephemeral images (`chat-temp/...`) are attached directly in chat.

    Note: Active storage `selected_file_ids` are strictly enforced out-of-band at the tool layer
    via LangGraph `RunnableConfig['configurable']['selected_file_ids']` and are never injected into the prompt.
    """
    if not attachments:
        return ""

    att_lines = []
    for att in attachments:
        mkey = att.get("minio_key") or att.get("temp_key") or ""
        fname = att.get("filename") or "attached_image.jpg"
        url = att.get("url") or att.get("preview_url") or f"/api/files/temp/{mkey}"
        att_lines.append(f"  - minio_key='{mkey}' | filename='{fname}' | preview='{url}'")
    return (
        "[User Attached Image(s) in Chat:\n"
        + "\n".join(att_lines)
        + "\nYou can call `inspect_image(image_id_or_key='<minio_key>', question='...')` to directly read/analyze the attached image with Vision LLM, "
        "or call `search_similar_images(reference_image_id_or_key='<minio_key>')` to find visually similar images in the storage.]"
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
        from app.routers.features_router import get_response_style_instruction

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

    return "\n\n".join(blocks)


class _ThinkingTagSplitter:
    """Stateful stream splitter that routes `<thinking>...</thinking>` content into thinking deltas."""

    def __init__(self) -> None:
        self.in_thinking = False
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
                idx = self.buffer.find("<thinking>")
                if idx != -1:
                    text_out += self.buffer[:idx]
                    self.buffer = self.buffer[idx + len("<thinking>") :]
                    self.in_thinking = True
                else:
                    # Hold back potential partial '<thinking>' prefix at the end of buffer
                    partial = 0
                    tag = "<thinking>"
                    for i in range(1, len(tag)):
                        if self.buffer.endswith(tag[:i]):
                            partial = i
                    if partial:
                        text_out += self.buffer[:-partial]
                        self.buffer = self.buffer[-partial:]
                    else:
                        text_out += self.buffer
                        self.buffer = ""
                    break
            else:
                idx = self.buffer.find("</thinking>")
                if idx != -1:
                    thinking_out += self.buffer[:idx]
                    self.buffer = self.buffer[idx + len("</thinking>") :].lstrip("\n")
                    self.in_thinking = False
                else:
                    partial = 0
                    tag = "</thinking>"
                    for i in range(1, len(tag)):
                        if self.buffer.endswith(tag[:i]):
                            partial = i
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


async def _stream_to_ws(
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
) -> None:
    from langchain_core.messages import AIMessage, HumanMessage

    # 0. Verify JWT Access Token or API Key & Model Entitlement if api_key is provided
    effective_model_id = (model_id or "").strip() or None
    if api_key and api_key.strip():
        from app.routers.auth_admin_router import verify_token_or_api_key

        key_info = verify_token_or_api_key(api_key.strip(), increment_usage=True)
        if not key_info.get("valid"):
            await websocket.send_json(
                {
                    "type": "error",
                    "error": key_info.get("error", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại."),
                }
            )
            return

        user_id = str(key_info.get("id") or user_id or "")
        allowed_models = key_info.get("allowed_models") or ["*"]
        if "*" not in allowed_models and key_info.get("role") != "admin":
            if effective_model_id and effective_model_id not in allowed_models:
                effective_model_id = key_info.get("default_model") or (
                    allowed_models[0] if allowed_models else None
                )
        if not effective_model_id:
            effective_model_id = key_info.get("default_model")

    # Resolve Project Workspace scope & instructions if project_id is active
    project_instructions = ""
    if project_id and project_id.strip():
        from app.routers.features_router import get_project_by_id_sync

        proj = get_project_by_id_sync(project_id.strip(), user_id=user_id)
        if proj:
            project_instructions = proj.get("custom_instructions") or ""
            proj_files = proj.get("file_ids") or []
            if proj_files and not selected_file_ids:
                selected_file_ids = list(proj_files)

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

    try:
        last_user_msg = ""
        last_attachments: Optional[List[dict[str, Any]]] = None
        for msg in reversed(messages):
            if msg.role == "user":
                last_user_msg = (msg.content or "").strip()
                last_attachments = msg.attachments
                if not selected_file_ids and msg.selected_file_ids:
                    selected_file_ids = msg.selected_file_ids
                break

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
                from app.routers.features_router import generate_conversation_title_async

                title = await generate_conversation_title_async(
                    [
                        {"role": "user", "content": last_user_msg},
                        {"role": "assistant", "content": assistant_reply[:400]},
                    ],
                    model_id=effective_model_id,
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

        # 1. Semantic Cache Lookup (only when not scoped to specific files/attachments/features and not a dynamic daily query)
        if last_user_msg and not has_scoped_context and not is_dynamic_daily_query:
            try:
                from app.services.cache_service import get_cache_service
                cached_result = await get_cache_service().get(last_user_msg)
                if cached_result:
                    logger.info(f"Serving query from semantic cache (similarity={cached_result.get('similarity')})")
                    if cached_result.get("citations"):
                        await websocket.send_json({
                            "type": "citations",
                            "citations": cached_result["citations"],
                        })
                    await websocket.send_json({
                        "type": "text_delta",
                        "text": cached_result["response"],
                        "content": cached_result["response"],
                    })
                    await _emit_auto_title(cached_result["response"])
                    await websocket.send_json({"type": "done"})
                    return
            except Exception as e:
                logger.debug(f"Semantic cache lookup skipped: {e}")

        # 2. Dynamic Query Routing (only when no files/images are explicitly selected/attached)
        if last_user_msg and not selected_file_ids and not last_attachments and not settings.strict_empty_file_scope:
            accumulated_direct = ""
            try:
                from langchain_core.messages import SystemMessage
                from app.prompts import load_prompt
                from app.services.registry import get_services
                from app.services.router_service import get_router_service
                from app.agent.context_optimizer import sanitize_and_normalize_messages
                from app.agent.llm import get_llm_for_model

                route_res = get_router_service().route(last_user_msg)
                if route_res.route == "direct":
                    logger.info(f"Direct conversation route selected ({route_res.reason}) for: '{last_user_msg[:50]}'")
                    if effective_model_id or temperature is not None:
                        llm = get_llm_for_model(model_id=effective_model_id, temperature=temperature)
                    else:
                        llm = get_services().llm
                    direct_msgs = sanitize_and_normalize_messages(messages)
                    if not direct_msgs:
                        direct_msgs = [HumanMessage(content=last_user_msg)]
                    feature_dir = _build_turn_feature_directives(turn_cfg_dict)
                    sys_content = f"{load_prompt('coordinator_system.md')}\n\n{_build_daily_runtime_context(user_id=user_id)}"
                    if feature_dir:
                        sys_content = f"{sys_content}\n\n{feature_dir}"
                    direct_msgs = [SystemMessage(content=sys_content)] + direct_msgs

                    direct_cfg = {"callbacks": callbacks} if callbacks else None
                    direct_splitter = _ThinkingTagSplitter()
                    async for chunk in llm.astream(direct_msgs, config=direct_cfg):
                        raw_c = getattr(chunk, "content", "")
                        chunk_text = ""
                        chunk_thinking = ""
                        if isinstance(raw_c, str):
                            chunk_text = raw_c
                        elif isinstance(raw_c, list):
                            for p in raw_c:
                                if isinstance(p, dict):
                                    if p.get("type") == "thinking" and p.get("thinking"):
                                        chunk_thinking += p["thinking"]
                                    elif p.get("text"):
                                        chunk_text += str(p["text"])
                                else:
                                    chunk_text += str(p)
                        if chunk_thinking:
                            await websocket.send_json({"type": "thinking_delta", "content": chunk_thinking})
                        if chunk_text:
                            t_out, txt_out = direct_splitter.feed(chunk_text)
                            if t_out:
                                await websocket.send_json({"type": "thinking_delta", "content": t_out})
                            if txt_out:
                                accumulated_direct += txt_out
                                await websocket.send_json({
                                    "type": "text_delta",
                                    "text": txt_out,
                                    "content": txt_out,
                                })

                    rem_think, rem_txt = direct_splitter.flush()
                    if rem_think:
                        await websocket.send_json({"type": "thinking_delta", "content": rem_think})
                    if rem_txt:
                        accumulated_direct += rem_txt
                        await websocket.send_json({"type": "text_delta", "text": rem_txt, "content": rem_txt})

                    await _emit_auto_title(accumulated_direct)
                    await websocket.send_json({"type": "done"})
                    return
            except Exception as e:
                if accumulated_direct:
                    # If we already streamed chunks, don't fall back to agent graph to avoid duplicate/conflicting tokens
                    logger.error(f"Error during direct routing stream after emitting tokens: {e}", exc_info=True)
                    await websocket.send_json({"type": "error", "error": f"Error during direct conversation: {str(e)}"})
                    return
                logger.warning(f"Direct routing fallback to agent graph: {e}")

        from app.agent.context_optimizer import trim_chat_history

        attachment_note = _build_attachment_context(last_attachments)

        raw_formatted = []
        for idx, msg in enumerate(messages):
            if msg.role == "user":
                content_str = msg.content or ""
                if idx == len(messages) - 1 and attachment_note:
                    content_str = f"{content_str}\n\n{attachment_note}".strip()
                raw_formatted.append(HumanMessage(content=content_str))
            else:
                raw_formatted.append(AIMessage(content=msg.content))

        formatted_messages = trim_chat_history(raw_formatted, max_messages=12, include_system=True)

        if not formatted_messages:
            logger.warning("No valid messages found after sanitization; creating fallback message")
            content_with_attachment = last_user_msg or "Hello"
            if attachment_note:
                content_with_attachment = f"{content_with_attachment}\n\n{attachment_note}".strip()
            formatted_messages = [HumanMessage(content=content_with_attachment)]

        if len(raw_formatted) != len(formatted_messages):
            logger.info(
                f"Context Optimizer: Trimmed chat history from {len(raw_formatted)} to {len(formatted_messages)} messages"
            )

        logger.info(
            f"Invoking compiled agent graph with {len(formatted_messages)} messages "
            f"(model={effective_model_id or settings.llm_model}, selected_file_ids={selected_file_ids}, "
            f"attachments={len(last_attachments or [])}, thinking={thinking_mode})"
        )

        accumulated_agent_text = ""
        accumulated_citations: List[dict[str, Any]] = []
        agent_splitter = _ThinkingTagSplitter()

        agent_config: dict[str, Any] = {
            "recursion_limit": settings.recursion_limit,
            "callbacks": callbacks,
            "configurable": turn_cfg_dict,
            "metadata": {
                "session_id": session_id,
                "agent_role": "coordinator",
                "selected_file_ids": selected_file_ids or [],
                "model_id": effective_model_id or settings.llm_model,
            },
            "run_name": "MainAgent",
        }

        if effective_model_id or temperature is not None or (enabled_tools is not None and "*" not in enabled_tools):
            active_graph = get_compiled_graph(
                model_id=effective_model_id,
                temperature=temperature,
                enabled_tools=enabled_tools,
            )
        else:
            active_graph = get_compiled_graph()

        async for event in active_graph.astream_events(
            {"messages": formatted_messages},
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
                                    if part.get("type") == "text" and part.get("text"):
                                        text_parts.append(part["text"])
                                    elif part.get("type") == "thinking" and part.get("thinking"):
                                        thinking_parts.append(part["thinking"])
                                    elif "text" in part and isinstance(part["text"], str):
                                        text_parts.append(part["text"])
                                elif hasattr(part, "text") and getattr(part, "text"):
                                    text_parts.append(str(getattr(part, "text")))
                            extracted_text = "".join(text_parts)
                            extracted_thinking = "".join(thinking_parts)

                        additional_kwargs = getattr(chunk, "additional_kwargs", {})
                        reasoning_content = additional_kwargs.get("reasoning_content")
                        if reasoning_content and isinstance(reasoning_content, str):
                            extracted_thinking += reasoning_content

                        if extracted_thinking:
                            await websocket.send_json({"type": "thinking_delta", "content": extracted_thinking})

                        if extracted_text:
                            t_out, txt_out = agent_splitter.feed(extracted_text)
                            if t_out:
                                await websocket.send_json({"type": "thinking_delta", "content": t_out})
                            if txt_out:
                                accumulated_agent_text += txt_out
                                await websocket.send_json({"type": "text_delta", "text": txt_out, "content": txt_out})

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

                if tool_name == "search_documents":
                    parsed_cits = _parse_citations_from_output(output_str)
                    if parsed_cits:
                        accumulated_citations.extend(parsed_cits)
                        await websocket.send_json({
                            "type": "citations",
                            "citations": parsed_cits,
                        })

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

        rem_think, rem_txt = agent_splitter.flush()
        if rem_think:
            await websocket.send_json({"type": "thinking_delta", "content": rem_think})
        if rem_txt:
            accumulated_agent_text += rem_txt
            await websocket.send_json({"type": "text_delta", "text": rem_txt, "content": rem_txt})

        await _emit_auto_title(accumulated_agent_text)
        await websocket.send_json({"type": "done"})
        logger.info("Agent response stream completed successfully.")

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
        try:
            await websocket.send_json({"type": "cancelled"})
        except Exception:
            pass
        raise

    except Exception as e:
        logger.error(f"Error during agent execution stream: {e}", exc_info=True)
        try:
            await websocket.send_json({"type": "error", "error": str(e)})
        except Exception:
            pass
    finally:
        if langfuse_handler:
            flush_langfuse(langfuse_handler)


@router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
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
                        from app.routers.auth_admin_router import resolve_user_from_refresh_cookie

                        cookie_user = resolve_user_from_refresh_cookie(rt_cookie)
                        if cookie_user and cookie_user.get("valid"):
                            user_id = str(cookie_user.get("id"))
                            from app.auth.security import create_access_token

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
                    _stream_to_ws(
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
