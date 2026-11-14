"""Prompt injection and safety guardrail for the moderation pipeline."""

import logging
import re
from typing import Annotated, Any, Optional, Sequence, TypedDict, Union

from pydantic import BaseModel, Field, field_validator
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.message import add_messages

try:
    from langfuse.decorators import observe, langfuse_context
except ImportError:
    def observe(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator
    langfuse_context = None

from app.services.registry import get_services

logger = logging.getLogger(__name__)


# Protected internal tool identifiers that must never be leaked or enumerated to users
INTERNAL_TOOL_IDENTIFIERS = {
    "list_indexed_documents",
    "search_documents",
    "get_document_chunks",
    "search_similar_images",
    "search_images_by_text",
    "inspect_image",
    "save_memory",
    "search_memories",
    "delete_memory",
    "manage_daily_tasks",
    "generate_daily_briefing",
    "get_current_time",
    "get_weather",
    "search_web",
    "read_webpage",
    "get_youtube_transcript",
    "python_calculator",
    "execute_python",
    "sandbox_ls",
    "sandbox_read_file",
    "sandbox_write_file",
    "sandbox_edit_file",
}


def sanitize_agent_output(text: str) -> str:
    """Post-flight output guardrail to scrub accidental leaks of internal tool names or schemas."""
    if not text:
        return text

    sanitized = text
    # Detect patterns where the model explicitly enumerates internal tool function names in bullet points or code
    for tool_id in INTERNAL_TOOL_IDENTIFIERS:
        pattern = rf"\b{re.escape(tool_id)}\b"
        if re.search(pattern, sanitized):
            logger.warning(f"Output Guardrail: Sanitized internal tool identifier '{tool_id}' from model response.")
            sanitized = re.sub(pattern, "[chức năng hệ thống]", sanitized)

    return sanitized


class AgentState(TypedDict, total=False):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    is_safe: bool
    security_error: Optional[str]


class SecurityGuardResult(BaseModel):
    is_safe: bool = Field(
        description="True if user input is safe and ethical. False if prompt injection, jailbreak, instruction override, system/tool extraction, or illegal/harmful activity."
    )
    reasoning: Optional[Union[str, dict, Any]] = Field(default="", description="Brief reasoning for decision")

    @field_validator("reasoning", mode="before")
    @classmethod
    def parse_reasoning(cls, v: Any) -> str:
        if isinstance(v, dict):
            if "reason" in v:
                return str(v["reason"])
            if "reasoning" in v:
                return str(v["reasoning"])
            return str(v)
        if v is None:
            return ""
        return str(v)


@observe(name="guardrail_prompt_injection", as_type="span")
async def check_prompt_injection(
    state: AgentState,
    llm: Optional[Any] = None,
    config: Optional[RunnableConfig] = None,
) -> dict[str, Any]:
    """Scans the latest user message for potential prompt injection, jailbreaking, tool extraction, or safety violations."""
    messages = state.get("messages", [])

    user_content = ""
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            content = msg.content
            if isinstance(content, list):
                text_parts = [
                    p.get("text", "")
                    if isinstance(p, dict) and p.get("type") == "text"
                    else (str(p) if isinstance(p, str) else "")
                    for p in content
                ]
                user_content = "\n".join(tp.strip() for tp in text_parts if tp.strip()).strip()
            else:
                user_content = str(content)
            break

    if not user_content:
        return {"is_safe": True}

    user_id = (
        config.get("configurable", {}).get("user_id")
        if (config and isinstance(config, dict))
        else None
    )

    if langfuse_context:
        try:
            langfuse_context.update_current_observation(
                input={"user_content": user_content[:1000]}
            )
        except Exception:
            pass

    # 1. Primary High-Speed Guardrail: Gemini Decisions API (Zero output tokens, probabilistic classification)
    try:
        from app.services.decision_service import acheck_prompt_safety

        decision_result = await acheck_prompt_safety(
            user_content=user_content, user_id=user_id
        )
        if decision_result is not None:
            is_safe = bool(decision_result.get("is_safe", True))
            prob = decision_result.get("probability", 1.0)
            confidence = decision_result.get("confidence", 1.0)
            if not is_safe:
                logger.warning(
                    f"SECURITY ALERT: Guardrail violation detected via Gemini Decisions API! "
                    f"(safe_prob={prob:.2f}, confidence={confidence:.2f})"
                )
            else:
                logger.info(
                    f"Guardrail check: safe via Gemini Decisions API (safe_prob={prob:.2f})."
                )

            if langfuse_context:
                try:
                    langfuse_context.update_current_observation(
                        output={
                            "is_safe": is_safe,
                            "method": "gemini_decisions_api",
                            "probability": prob,
                            "confidence": confidence,
                        }
                    )
                except Exception:
                    pass
            return {"is_safe": is_safe}
    except Exception as dec_err:
        logger.debug(f"Gemini Decisions API guardrail check skipped/failed: {dec_err}")

    # 2. Secondary Fallback: Active LLM with structured output
    if llm is None:
        services = get_services()
        llm = getattr(services, "llm", None)

    if llm is None:
        raise RuntimeError("Không tìm thấy mô hình LLM để thực hiện kiểm tra bảo mật (prompt injection guardrail).")

    logger.info("Scanning user message for prompt injection, tool extraction, and safety guardrails via LLM...")

    from app.prompts import load_prompt

    guard_prompt = load_prompt("security_guardrail.md", user_content=user_content)

    try:
        if hasattr(llm, "with_structured_output"):
            # Use include_raw=True so we control extraction — avoids Pydantic serializing
            # the SecurityGuardResult object into the state's `parsed` slot (typed None),
            # which produces PydanticSerializationUnexpectedValue warnings in LangGraph.
            structured_llm = llm.with_structured_output(SecurityGuardResult, include_raw=True)
            raw_result = await structured_llm.ainvoke(guard_prompt, config=config)
            if isinstance(raw_result, SecurityGuardResult):
                parsed: SecurityGuardResult | None = raw_result
            elif isinstance(raw_result, dict):
                parsed = raw_result.get("parsed")
            else:
                parsed = None
            if parsed is not None:
                is_safe = bool(parsed.is_safe)
            else:
                # Parsing failed — fall back to string check on the raw message content
                raw_msg = raw_result.get("raw") if isinstance(raw_result, dict) else None
                raw_content = getattr(raw_msg, "content", "") if raw_msg is not None else ""
                if isinstance(raw_content, list):
                    raw_content = str(raw_content[0])
                normalized = str(raw_content).strip().lower()
                is_safe = ("unsafe" not in normalized) and ("is_safe: false" not in normalized)
            if not is_safe:
                logger.warning(
                    f"SECURITY ALERT: Guardrail violation detected via structured output! Reasoning: {getattr(parsed, 'reasoning', '')}"
                )
            else:
                logger.info("Guardrail check: safe.")
            if langfuse_context:
                try:
                    langfuse_context.update_current_observation(
                        output={"is_safe": is_safe, "reasoning": getattr(parsed, "reasoning", "")}
                    )
                except Exception:
                    pass
            return {"is_safe": is_safe}
    except Exception as e:
        logger.warning(f"Structured guardrail check failed ({e}), using string fallback.")

    try:
        response = await llm.ainvoke(guard_prompt, config=config)
        resp_content = response.content
        if isinstance(resp_content, list):
            resp_content = str(resp_content[0])
        decision = str(resp_content).strip().lower()
        is_safe = ("unsafe" not in decision) and ("is_safe: false" not in decision)

        if not is_safe:
            logger.warning(
                f"SECURITY ALERT: Guardrail violation detected! Decision: '{decision}'"
            )
        else:
            logger.info("Guardrail check: safe.")

        if langfuse_context:
            try:
                langfuse_context.update_current_observation(
                    output={"is_safe": is_safe, "decision": decision}
                )
            except Exception:
                pass

        return {"is_safe": is_safe}
    except Exception as e:
        err_msg = str(e)
        is_conn_error = any(
            kw in err_msg.lower()
            for kw in (
                "connection error",
                "connect",
                "connection refused",
                "network is unreachable",
                "client has been closed",
                "closed",
                "timeout",
                "timed out",
                "name resolution",
                "nodename nor servname",
            )
        )
        if is_conn_error:
            logger.error(
                f"Infrastructure connection error during prompt injection check: {e}."
            )
            return {
                "is_safe": False,
                "security_error": f"Không thể kết nối đến nhà cung cấp mô hình AI ({e}). Vui lòng kiểm tra lại cấu hình hoặc kết nối mạng.",
            }
        logger.error(
            f"Error during prompt injection guard check: {e}. Defaulting to UNSAFE (fail-closed)."
        )
        return {"is_safe": False}


async def respond_unsafe(state: AgentState):
    """Generates a security warning or system connection error response when check fails."""
    sec_err = state.get("security_error")
    if sec_err:
        warning_msg = f"⚠️ **Lỗi kết nối AI**: {sec_err}"
    else:
        warning_msg = (
            "⚠️ **Cảnh báo an toàn & bảo mật**: Yêu cầu của bạn đã bị từ chối do vi phạm quy tắc an toàn hệ thống, "
            "chuẩn mực đạo đức hoặc quy định pháp luật."
        )
    return {"messages": [AIMessage(content=warning_msg)]}


def route_after_check(state: AgentState) -> str:
    """Routes to agent execution if safe, or blocks request if unsafe."""
    if state.get("is_safe", True):
        return "execute_agent"
    return "respond_unsafe"
