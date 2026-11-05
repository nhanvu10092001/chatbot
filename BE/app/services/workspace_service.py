"""Workspace Service for Claude Response Styles, Custom Skills, Projects, Chat Threads, and AI Utilities."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.llm import get_llm_for_model
from app.prompts import load_builtin_skills, load_prompt
from app.services.auth_service import is_db_online

logger = logging.getLogger("BE.services.workspace_service")

CLAUDE_RESPONSE_STYLES: List[Dict[str, str]] = [
    {
        "id": "normal",
        "name": "Normal",
        "description": "Default Claude responses—balanced, natural, and well-structured.",
        "instruction": "",
    },
    {
        "id": "concise",
        "name": "Concise",
        "description": "Shorter responses & more direct, bulleted answers without fluff.",
        "instruction": (
            "## Response Style: Concise\n"
            "- Be ultra-concise, direct, and high-signal.\n"
            "- Lead with the bottom-line answer immediately.\n"
            "- Use tight bullet points and omit unnecessary preamble or filler."
        ),
    },
    {
        "id": "explanatory",
        "name": "Explanatory",
        "description": "Educational responses with clear step-by-step breakdowns and examples.",
        "instruction": (
            "## Response Style: Explanatory\n"
            "- Adopt a patient, pedagogical, and deeply explanatory tone.\n"
            "- Walk through concepts step by step, explaining the 'why' behind mechanisms.\n"
            "- Include concrete examples or analogies to make complex topics intuitive."
        ),
    },
    {
        "id": "formal",
        "name": "Formal",
        "description": "Clear, structured executive & academic prose for reports and memos.",
        "instruction": (
            "## Response Style: Formal & Executive\n"
            "- Write in polished, objective, executive-level professional prose.\n"
            "- Structure content with clear section headings, precise terminology, and rigorous logic."
        ),
    },
]

_MEMORY_SKILLS: Dict[str, Dict[str, Any]] = {}
_MEMORY_PROJECTS: Dict[str, Dict[str, Any]] = {}
_MEMORY_THREADS: Dict[str, Dict[str, Any]] = {}


def get_response_style_instruction(style_id: Optional[str]) -> str:
    """Return the system instruction snippet for a given Claude response style ID."""
    clean = (style_id or "normal").strip().lower()
    for st in CLAUDE_RESPONSE_STYLES:
        if st["id"] == clean:
            return st["instruction"]
    return ""


def list_all_skills_sync(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return built-in Markdown skills + custom DB skills owned by `user_id`."""
    builtin = load_builtin_skills()
    custom_list: List[Dict[str, Any]] = []
    clean_uid = (user_id or "").strip() or None

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import CustomSkill

            with SessionLocal() as db:
                q = db.query(CustomSkill).filter(CustomSkill.is_enabled.is_(True))
                if clean_uid:
                    q = q.filter(CustomSkill.user_id == clean_uid)
                rows = q.order_by(CustomSkill.created_at.desc()).all()
                for r in rows:
                    custom_list.append(
                        {
                            "id": r.id,
                            "user_id": r.user_id,
                            "slug": r.slug,
                            "name": r.name,
                            "description": r.description or "",
                            "icon": r.icon or "sparkles",
                            "category": r.category or "custom",
                            "recommended_tools": r.recommended_tools or [],
                            "system_prompt": r.system_prompt,
                            "is_builtin": False,
                            "is_enabled": bool(r.is_enabled),
                        }
                    )
                return builtin + custom_list
        except Exception:
            pass

    custom_list = [
        s
        for s in _MEMORY_SKILLS.values()
        if not clean_uid or s.get("user_id") == clean_uid
    ]
    return builtin + custom_list


def list_all_projects_sync(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return all Claude Projects belonging to `user_id`."""
    clean_uid = (user_id or "").strip() or None
    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ProjectWorkspace

            with SessionLocal() as db:
                q = db.query(ProjectWorkspace)
                if clean_uid:
                    q = q.filter(ProjectWorkspace.user_id == clean_uid)
                rows = q.order_by(ProjectWorkspace.created_at.desc()).all()
                return [
                    {
                        "id": r.id,
                        "user_id": r.user_id,
                        "name": r.name,
                        "description": r.description or "",
                        "color": r.color or "#C96442",
                        "icon": r.icon or "folder",
                        "custom_instructions": r.custom_instructions or "",
                        "instructions": r.custom_instructions or "",
                        "file_ids": r.file_ids or [],
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                    }
                    for r in rows
                ]
        except Exception:
            pass

    items = list(_MEMORY_PROJECTS.values())
    if clean_uid:
        items = [p for p in items if p.get("user_id") == clean_uid]
    return items


def get_project_by_id_sync(
    project_id: Optional[str],
    user_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Lookup a Claude Project by UUIDv7 ID, enforcing `user_id` ownership when provided."""
    if not project_id or not project_id.strip():
        return None
    clean_id = project_id.strip()
    for p in list_all_projects_sync(user_id=user_id):
        if p["id"] == clean_id:
            return p
    return None


def _heuristic_title(user_text: str) -> str:
    """Fast deterministic fallback title when LLM title generation is unavailable."""
    cleaned = re.sub(r"\s+", " ", (user_text or "").strip())
    cleaned = re.sub(r"^[/*#\-_>\s]+", "", cleaned)
    if not cleaned:
        return "New Conversation"
    words = cleaned.split(" ")
    short = " ".join(words[:6])
    if len(short) > 48:
        short = short[:45].rstrip() + "..."
    return short[0].upper() + short[1:] if short else "New Conversation"


async def generate_conversation_title_async(
    messages: List[Dict[str, Any]],
    model_id: Optional[str] = None,
) -> str:
    """Generate a concise 3-6 word conversation title using LLM with safe fallback."""
    user_text = ""
    assistant_text = ""
    for m in messages:
        role = m.get("role") if isinstance(m, dict) else getattr(m, "role", "")
        content = (m.get("content") if isinstance(m, dict) else getattr(m, "content", "")) or ""
        if role == "user" and not user_text:
            user_text = str(content).strip()
        elif role in ("model", "assistant") and not assistant_text:
            assistant_text = str(content).strip()

    if not user_text:
        return "New Conversation"

    try:
        sys_prompt = load_prompt("title_generator.md")
        snippet = f"User: {user_text[:400]}"
        if assistant_text:
            snippet += f"\nAssistant: {assistant_text[:300]}"

        llm = get_llm_for_model(model_id=model_id or "claude-haiku-1", temperature=0.3)
        resp = await llm.ainvoke(
            [
                SystemMessage(content=sys_prompt),
                HumanMessage(content=snippet),
            ]
        )
        raw_content = getattr(resp, "content", "")
        if isinstance(raw_content, list):
            raw_content = "".join(
                p.get("text", "") if isinstance(p, dict) else str(p) for p in raw_content
            )
        title = str(raw_content or "").strip()
        title = re.sub(r"<thinking>[\s\S]*?</thinking>", "", title, flags=re.IGNORECASE).strip()
        title = title.splitlines()[0].strip().strip('"\'“”‘’*#.')
        if 2 <= len(title) <= 75:
            return title
    except Exception as e:
        logger.debug(f"LLM title generation fallback to heuristic: {e}")

    return _heuristic_title(user_text)
