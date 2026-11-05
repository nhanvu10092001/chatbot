"""FastAPI router for Claude Capabilities, Skills, Projects, Writing Styles, Chat Threads, AI Title Generation, and Prompt Improver."""

from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.agent.llm import get_llm_for_model
from app.agent.tools import get_tools_catalog
from app.auth.dependencies import get_current_user
from app.prompts import load_builtin_skills, load_prompt
from app.routers.auth_admin_router import _is_db_online
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.features_router")

router = APIRouter(prefix="/api", tags=["claude_features"])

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

    if _is_db_online():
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
    if _is_db_online():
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


# =====================================================================
# Request Schemas
# =====================================================================


class CreateSkillRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = None
    description: Optional[str] = ""
    icon: str = "sparkles"
    category: str = "custom"
    system_prompt: str = Field(..., min_length=5)
    recommended_tools: List[str] = Field(default_factory=list)


class CreateOrUpdateProjectRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = "#C96442"
    icon: Optional[str] = "folder"
    custom_instructions: Optional[str] = None
    instructions: Optional[str] = None
    file_ids: Optional[List[str]] = None


class UpsertChatThreadRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=300)
    project_id: Optional[str] = None
    is_starred: bool = False
    messages: List[Dict[str, Any]] = Field(default_factory=list)


class GenerateTitleRequest(BaseModel):
    messages: List[Dict[str, Any]]
    model_id: Optional[str] = None


class EnhancePromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    model_id: Optional[str] = None


# =====================================================================
# Endpoints (All Protected by get_current_user)
# =====================================================================


@router.get("/capabilities")
async def get_capabilities(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Return models (filtered by user permissions), tools, skills, response styles, and user projects."""
    uid = str(current_user["id"])
    models = current_user.get("models", [])
    default_model = current_user.get("default_model") or (
        models[0]["id"] if models else "claude-sonnet-4-6"
    )

    return {
        "models": models,
        "default_model": default_model,
        "tools": get_tools_catalog(),
        "skills": list_all_skills_sync(user_id=uid),
        "styles": CLAUDE_RESPONSE_STYLES,
        "projects": list_all_projects_sync(user_id=uid),
    }


@router.get("/skills")
async def get_skills(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List all built-in and current user's custom Claude skills."""
    uid = str(current_user["id"])
    return {"skills": list_all_skills_sync(user_id=uid)}


@router.post("/skills")
async def create_custom_skill(
    req: CreateSkillRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Create a new custom Claude skill owned by the current user."""
    uid = str(current_user["id"])
    raw_slug = req.slug.strip() if req.slug else req.name.lower().strip()
    clean_slug = re.sub(r"[^a-z0-9\-]+", "-", raw_slug).strip("-") or f"skill-{uuid7_str()[:6]}"
    new_id = uuid7_str()

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import CustomSkill

            with SessionLocal() as db:
                existing = db.query(CustomSkill).filter(CustomSkill.slug == clean_slug).first()
                if existing:
                    clean_slug = f"{clean_slug}-{new_id[:4]}"
                rec = CustomSkill(
                    id=new_id,
                    user_id=uid,
                    name=req.name.strip(),
                    slug=clean_slug,
                    description=(req.description or "").strip(),
                    icon=req.icon or "sparkles",
                    category=req.category or "custom",
                    system_prompt=req.system_prompt.strip(),
                    recommended_tools=req.recommended_tools or [],
                    is_enabled=True,
                )
                db.add(rec)
                db.commit()
                db.refresh(rec)
                return {
                    "id": rec.id,
                    "user_id": rec.user_id,
                    "slug": rec.slug,
                    "name": rec.name,
                    "description": rec.description or "",
                    "icon": rec.icon,
                    "category": rec.category,
                    "recommended_tools": rec.recommended_tools or [],
                    "system_prompt": rec.system_prompt,
                    "is_builtin": False,
                    "is_enabled": True,
                }
        except Exception:
            pass

    item = {
        "id": new_id,
        "user_id": uid,
        "slug": clean_slug,
        "name": req.name.strip(),
        "description": (req.description or "").strip(),
        "icon": req.icon or "sparkles",
        "category": req.category or "custom",
        "recommended_tools": req.recommended_tools or [],
        "system_prompt": req.system_prompt.strip(),
        "is_builtin": False,
        "is_enabled": True,
    }
    _MEMORY_SKILLS[new_id] = item
    return item


@router.delete("/skills/{skill_id}")
async def delete_custom_skill(
    skill_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Delete a custom skill by ID (must be owned by the current user)."""
    uid = str(current_user["id"])
    if skill_id.startswith("builtin:"):
        raise HTTPException(status_code=400, detail="Built-in skills cannot be deleted.")

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import CustomSkill

            with SessionLocal() as db:
                rec = (
                    db.query(CustomSkill)
                    .filter(CustomSkill.id == skill_id, CustomSkill.user_id == uid)
                    .first()
                )
                if not rec:
                    raise HTTPException(status_code=404, detail=f"Skill '{skill_id}' not found")
                db.delete(rec)
                db.commit()
                _MEMORY_SKILLS.pop(skill_id, None)
                return {"deleted": True, "id": skill_id}
        except HTTPException:
            raise
        except Exception:
            pass

    sk = _MEMORY_SKILLS.get(skill_id)
    if sk and sk.get("user_id") == uid:
        del _MEMORY_SKILLS[skill_id]
        return {"deleted": True, "id": skill_id}
    raise HTTPException(status_code=404, detail=f"Skill '{skill_id}' not found")


@router.get("/projects")
async def get_projects(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List all Claude Projects belonging to the current user."""
    uid = str(current_user["id"])
    return {"projects": list_all_projects_sync(user_id=uid)}


@router.post("/projects")
async def create_project(
    req: CreateOrUpdateProjectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Create a new Claude Project workspace owned by the current user."""
    uid = str(current_user["id"])
    if not req.name or not req.name.strip():
        raise HTTPException(status_code=400, detail="Project name is required.")
    new_id = uuid7_str()

    resolved_instructions = (
        req.custom_instructions
        if req.custom_instructions is not None
        else (req.instructions or "")
    ).strip()

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ProjectWorkspace

            with SessionLocal() as db:
                rec = ProjectWorkspace(
                    id=new_id,
                    user_id=uid,
                    name=req.name.strip(),
                    description=(req.description or "").strip(),
                    color=req.color or "#C96442",
                    icon=req.icon or "folder",
                    custom_instructions=resolved_instructions,
                    file_ids=req.file_ids or [],
                )
                db.add(rec)
                db.commit()
                db.refresh(rec)
                return {
                    "id": rec.id,
                    "user_id": rec.user_id,
                    "name": rec.name,
                    "description": rec.description or "",
                    "color": rec.color,
                    "icon": rec.icon,
                    "custom_instructions": rec.custom_instructions or "",
                    "instructions": rec.custom_instructions or "",
                    "file_ids": rec.file_ids or [],
                    "created_at": rec.created_at.isoformat() if rec.created_at else None,
                }
        except Exception:
            pass

    item = {
        "id": new_id,
        "user_id": uid,
        "name": req.name.strip(),
        "description": (req.description or "").strip(),
        "color": req.color or "#C96442",
        "icon": req.icon or "folder",
        "custom_instructions": resolved_instructions,
        "instructions": resolved_instructions,
        "file_ids": req.file_ids or [],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _MEMORY_PROJECTS[new_id] = item
    return item


@router.patch("/projects/{project_id}")
@router.put("/projects/{project_id}")
async def update_project(
    project_id: str,
    req: CreateOrUpdateProjectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Update a Claude Project's instructions, scoped files, or metadata (must be owned by current user)."""
    uid = str(current_user["id"])
    resolved_instr = (
        req.custom_instructions
        if req.custom_instructions is not None
        else req.instructions
    )
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ProjectWorkspace

            with SessionLocal() as db:
                rec = (
                    db.query(ProjectWorkspace)
                    .filter(ProjectWorkspace.id == project_id, ProjectWorkspace.user_id == uid)
                    .first()
                )
                if not rec:
                    raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
                if req.name is not None:
                    rec.name = req.name.strip()
                if req.description is not None:
                    rec.description = req.description.strip()
                if req.color is not None:
                    rec.color = req.color
                if req.icon is not None:
                    rec.icon = req.icon
                if resolved_instr is not None:
                    rec.custom_instructions = resolved_instr.strip()
                if req.file_ids is not None:
                    rec.file_ids = req.file_ids
                db.commit()
                db.refresh(rec)
                return {
                    "id": rec.id,
                    "user_id": rec.user_id,
                    "name": rec.name,
                    "description": rec.description or "",
                    "color": rec.color,
                    "icon": rec.icon,
                    "custom_instructions": rec.custom_instructions or "",
                    "instructions": rec.custom_instructions or "",
                    "file_ids": rec.file_ids or [],
                    "created_at": rec.created_at.isoformat() if rec.created_at else None,
                }
        except HTTPException:
            raise
        except Exception:
            pass

    p = _MEMORY_PROJECTS.get(project_id)
    if not p or p.get("user_id") != uid:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    if req.name is not None:
        p["name"] = req.name.strip()
    if req.description is not None:
        p["description"] = req.description.strip()
    if req.color is not None:
        p["color"] = req.color
    if resolved_instr is not None:
        p["custom_instructions"] = resolved_instr.strip()
        p["instructions"] = resolved_instr.strip()
    if req.file_ids is not None:
        p["file_ids"] = req.file_ids
    return p


@router.delete("/projects/{project_id}")
async def delete_project(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Delete a Claude Project by UUIDv7 ID (must be owned by current user)."""
    uid = str(current_user["id"])
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ProjectWorkspace

            with SessionLocal() as db:
                rec = (
                    db.query(ProjectWorkspace)
                    .filter(ProjectWorkspace.id == project_id, ProjectWorkspace.user_id == uid)
                    .first()
                )
                if not rec:
                    raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
                db.delete(rec)
                db.commit()
                _MEMORY_PROJECTS.pop(project_id, None)
                return {"deleted": True, "id": project_id}
        except HTTPException:
            raise
        except Exception:
            pass

    p = _MEMORY_PROJECTS.get(project_id)
    if p and p.get("user_id") == uid:
        del _MEMORY_PROJECTS[project_id]
        return {"deleted": True, "id": project_id}
    raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")


# =====================================================================
# Per-User Chat Thread Persistence Endpoints
# =====================================================================


@router.get("/chat/threads")
async def list_chat_threads(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List all chat threads belonging to the authenticated user."""
    uid = str(current_user["id"])
    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread

            with SessionLocal() as db:
                rows = (
                    db.query(ChatThread)
                    .filter(ChatThread.user_id == uid)
                    .order_by(ChatThread.updated_at.desc())
                    .all()
                )
                return {
                    "threads": [
                        {
                            "id": r.id,
                            "user_id": r.user_id,
                            "title": r.title,
                            "projectId": r.project_id,
                            "isStarred": bool(r.is_starred),
                            "messages": r.messages or [],
                            "updatedAt": int(r.updated_at.timestamp() * 1000) if r.updated_at else 0,
                        }
                        for r in rows
                    ]
                }
        except Exception:
            pass

    threads = [
        t
        for t in _MEMORY_THREADS.values()
        if t.get("user_id") == uid
    ]
    threads.sort(key=lambda t: t.get("updatedAt", 0), reverse=True)
    return {"threads": threads}


@router.put("/chat/threads/{thread_id}")
async def upsert_chat_thread(
    thread_id: str,
    req: UpsertChatThreadRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Create or update a conversation thread owned by the authenticated user."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip()
    now = datetime.now(timezone.utc)

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread

            with SessionLocal() as db:
                rec = db.query(ChatThread).filter(ChatThread.id == clean_tid).first()
                if rec and rec.user_id != uid:
                    raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập cuộc hội thoại này.")
                if rec:
                    rec.title = (req.title or "New Chat").strip()
                    rec.project_id = req.project_id
                    rec.is_starred = bool(req.is_starred)
                    rec.messages = req.messages or []
                    rec.updated_at = now
                else:
                    rec = ChatThread(
                        id=clean_tid,
                        user_id=uid,
                        title=(req.title or "New Chat").strip(),
                        project_id=req.project_id,
                        is_starred=bool(req.is_starred),
                        messages=req.messages or [],
                        created_at=now,
                        updated_at=now,
                    )
                    db.add(rec)
                db.commit()
                db.refresh(rec)
                return {
                    "id": rec.id,
                    "user_id": rec.user_id,
                    "title": rec.title,
                    "projectId": rec.project_id,
                    "isStarred": bool(rec.is_starred),
                    "messages": rec.messages or [],
                    "updatedAt": int(rec.updated_at.timestamp() * 1000) if rec.updated_at else int(now.timestamp() * 1000),
                }
        except HTTPException:
            raise
        except Exception:
            pass

    existing = _MEMORY_THREADS.get(clean_tid)
    if existing and existing.get("user_id") != uid:
        raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập cuộc hội thoại này.")

    item = {
        "id": clean_tid,
        "user_id": uid,
        "title": (req.title or "New Chat").strip(),
        "projectId": req.project_id,
        "isStarred": bool(req.is_starred),
        "messages": req.messages or [],
        "updatedAt": int(now.timestamp() * 1000),
    }
    _MEMORY_THREADS[clean_tid] = item
    return item


@router.delete("/chat/threads/{thread_id}")
async def delete_chat_thread(
    thread_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Delete a conversation thread owned by the authenticated user."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip()

    if _is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread

            with SessionLocal() as db:
                rec = (
                    db.query(ChatThread)
                    .filter(ChatThread.id == clean_tid, ChatThread.user_id == uid)
                    .first()
                )
                if not rec:
                    raise HTTPException(status_code=404, detail="Chat thread not found.")
                db.delete(rec)
                db.commit()
                _MEMORY_THREADS.pop(clean_tid, None)
                return {"deleted": True, "id": clean_tid}
        except HTTPException:
            raise
        except Exception:
            pass

    th = _MEMORY_THREADS.get(clean_tid)
    if th and th.get("user_id") == uid:
        del _MEMORY_THREADS[clean_tid]
        return {"deleted": True, "id": clean_tid}
    raise HTTPException(status_code=404, detail="Chat thread not found.")


@router.post("/chat/generate-title")
async def generate_chat_title(
    req: GenerateTitleRequest,
    _current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Generate a concise 3-6 word title for a conversation."""
    title = await generate_conversation_title_async(req.messages, model_id=req.model_id)
    return {"title": title}


@router.post("/chat/enhance-prompt")
async def enhance_user_prompt(
    req: EnhancePromptRequest,
    _current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Improve and structure a user's draft prompt using Claude Prompt Improver."""
    draft = (req.prompt or "").strip()
    if not draft:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    try:
        sys_prompt = load_prompt("prompt_improver.md")
        llm = get_llm_for_model(model_id=req.model_id or "claude-haiku-1", temperature=0.4)
        resp = await llm.ainvoke(
            [
                SystemMessage(content=sys_prompt),
                HumanMessage(content=draft),
            ]
        )
        raw_content = getattr(resp, "content", "")
        if isinstance(raw_content, list):
            raw_content = "".join(
                p.get("text", "") if isinstance(p, dict) else str(p) for p in raw_content
            )
        cleaned = str(raw_content or "").strip()
        cleaned = re.sub(r"<thinking>[\s\S]*?</thinking>", "", cleaned, flags=re.IGNORECASE).strip()
        if cleaned:
            return {"enhanced_prompt": cleaned}
    except Exception as e:
        logger.warning(f"Enhance prompt fallback: {e}")

    return {
        "enhanced_prompt": (
            f"{draft}\n\n"
            "Hãy trình bày câu trả lời rõ ràng, có cấu trúc mạch lạc, kèm ví dụ minh họa hoặc mã nguồn cụ thể nếu phù hợp."
        )
    }
