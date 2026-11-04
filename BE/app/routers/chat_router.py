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


def _build_scope_and_attachment_context(
    selected_file_ids: Optional[List[str]],
    attachments: Optional[List[dict[str, Any]]],
) -> str:
    """Build an explicit system/context note for the agent when files are selected by UUIDv7 or images are attached in chat."""
    notes: List[str] = []

    if selected_file_ids:
        try:
            from app.services.document_service import list_documents
            matched_files = list_documents(file_ids=selected_file_ids)
            if matched_files:
                file_lines = [
                    f"  - file_id='{f['id']}' | filename='{f['filename']}' | type='{f['file_type']}' | status='{f['status']}'"
                    for f in matched_files
                ]
                notes.append(
                    "[Active File Storage Scope — User selected the following file(s) by UUIDv7 `file_id`:\n"
                    + "\n".join(file_lines)
                    + "\nUse these exact `file_id`(s) when calling `search_documents`, `get_document_chunks`, `inspect_image`, or `search_similar_images`.]"
                )
            else:
                notes.append(
                    f"[Active File Storage Scope — User selected file_ids={selected_file_ids}. Filter your tool calls to these UUIDv7 `file_id`s.]"
                )
        except Exception as e:
            logger.debug(f"Could not resolve selected_file_ids metadata: {e}")
            notes.append(f"[Active File Storage Scope — Selected UUIDv7 file_ids={selected_file_ids}]")

    if attachments:
        att_lines = []
        for att in attachments:
            mkey = att.get("minio_key") or ""
            fname = att.get("filename") or "attached_image.jpg"
            url = att.get("url") or f"/api/files/temp/{mkey}"
            att_lines.append(f"  - minio_key='{mkey}' | filename='{fname}' | preview='{url}'")
        notes.append(
            "[User Attached Image(s) in Chat:\n"
            + "\n".join(att_lines)
            + "\nYou can call `inspect_image(image_id_or_key='<minio_key>', question='...')` to directly read/analyze the attached image with Vision LLM, "
            "or call `search_similar_images(reference_image_id_or_key='<minio_key>')` to find visually similar images in the storage.]"
        )

    return "\n\n".join(notes)


async def _stream_to_ws(
    websocket: WebSocket,
    messages: List[Message],
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    selected_file_ids: Optional[List[str]] = None,
) -> None:
    from langchain_core.messages import AIMessage, HumanMessage

    langfuse_handler = get_langfuse_callback_handler(
        session_id=session_id,
        user_id=user_id,
        tags=["chat_stream"],
        metadata={
            "num_messages": len(messages),
            "selected_file_ids": selected_file_ids or [],
        },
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

        has_scoped_context = bool(selected_file_ids or last_attachments)

        # 1. Semantic Cache Lookup (only when not scoped to specific files/attachments)
        if last_user_msg and not has_scoped_context:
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
                    await websocket.send_json({"type": "done"})
                    return
            except Exception as e:
                logger.debug(f"Semantic cache lookup skipped: {e}")

        # 2. Dynamic Query Routing (only when no files/images are explicitly selected/attached)
        if last_user_msg and not has_scoped_context:
            accumulated_direct = ""
            try:
                from app.services.registry import get_services
                from app.services.router_service import get_router_service
                from app.agent.context_optimizer import sanitize_and_normalize_messages
                route_res = get_router_service().route(last_user_msg)
                if route_res.route == "direct":
                    logger.info(f"Direct conversation route selected ({route_res.reason}) for: '{last_user_msg[:50]}'")
                    llm = get_services().llm
                    direct_msgs = sanitize_and_normalize_messages(messages)
                    if not direct_msgs:
                        direct_msgs = [HumanMessage(content=last_user_msg)]

                    direct_cfg = {"callbacks": callbacks} if callbacks else None
                    async for chunk in llm.astream(direct_msgs, config=direct_cfg):
                        raw_c = getattr(chunk, "content", "")
                        chunk_text = ""
                        if isinstance(raw_c, str):
                            chunk_text = raw_c
                        elif isinstance(raw_c, list):
                            chunk_text = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in raw_c)
                        if chunk_text:
                            accumulated_direct += chunk_text
                            await websocket.send_json({
                                "type": "text_delta",
                                "text": chunk_text,
                                "content": chunk_text,
                            })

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

        scope_note = await asyncio.to_thread(
            _build_scope_and_attachment_context, selected_file_ids, last_attachments
        )

        raw_formatted = []
        for idx, msg in enumerate(messages):
            if msg.role == "user":
                content_str = msg.content or ""
                if idx == len(messages) - 1 and scope_note:
                    content_str = f"{content_str}\n\n{scope_note}".strip()
                raw_formatted.append(HumanMessage(content=content_str))
            else:
                raw_formatted.append(AIMessage(content=msg.content))

        formatted_messages = trim_chat_history(raw_formatted, max_messages=12, include_system=True)

        if not formatted_messages:
            logger.warning("No valid messages found after sanitization; creating fallback message")
            content_with_scope = last_user_msg or "Hello"
            if scope_note:
                content_with_scope = f"{content_with_scope}\n\n{scope_note}".strip()
            formatted_messages = [HumanMessage(content=content_with_scope)]

        if len(raw_formatted) != len(formatted_messages):
            logger.info(
                f"Context Optimizer: Trimmed chat history from {len(raw_formatted)} to {len(formatted_messages)} messages"
            )

        logger.info(
            f"Invoking compiled agent graph with {len(formatted_messages)} messages "
            f"(selected_file_ids={selected_file_ids}, attachments={len(last_attachments or [])})"
        )

        accumulated_agent_text = ""
        accumulated_citations: List[dict[str, Any]] = []

        agent_config: dict[str, Any] = {
            "recursion_limit": settings.recursion_limit,
            "callbacks": callbacks,
            "configurable": {
                "selected_file_ids": selected_file_ids or [],
            },
            "metadata": {
                "session_id": session_id,
                "agent_role": "coordinator",
                "selected_file_ids": selected_file_ids or [],
            },
            "run_name": "MainAgent",
        }

        async for event in get_compiled_graph().astream_events(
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
                            accumulated_agent_text += extracted_text
                            await websocket.send_json({"type": "text_delta", "text": extracted_text, "content": extracted_text})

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

        await websocket.send_json({"type": "done"})
        logger.info("Agent response stream completed successfully.")

        if last_user_msg and accumulated_agent_text and not has_scoped_context:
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
                messages = [Message(**m) if isinstance(m, dict) else m for m in raw_messages]
                streaming_task = asyncio.create_task(
                    _stream_to_ws(
                        websocket,
                        messages,
                        session_id=session_id,
                        user_id=user_id,
                        selected_file_ids=selected_file_ids,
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
