"""FastAPI router for Claude Capabilities, Skills, Projects, Writing Styles, AI Title Generation, and Prompt Improver."""

from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException, Query
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.agent.llm import get_llm_for_model
from app.agent.tools import get_tools_catalog
from app.prompts import get_skill_prompt_by_id_or_slug, load_builtin_skills, load_prompt
from app.routers.auth_admin_router import (
    extract_api_key_from_headers,
    verify_api_key_and_resolve_models,
)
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


def get_response_style_instruction(style_id: Optional[str]) -> str:
    """Return the system instruction snippet for a given Claude response style ID."""
    clean = (style_id or "normal").strip().lower()
    for st in CLAUDE_RESPONSE_STYLES:
        if st["id"] == clean:
            return st["instruction"]
    return ""


def list_all_skills_sync() -> List[Dict[str, Any]]:
    """Return built-in Markdown skills + custom DB skills."""
    builtin = load_builtin_skills()
    custom_list: List[Dict[str, Any]] = []
    try:
        from app.database import SessionLocal
        from app.models import CustomSkill

        db = SessionLocal()
        try:
            rows = (
                db.query(CustomSkill)
                .filter(CustomSkill.is_enabled.is_(True))
                .order_by(CustomSkill.created_at.desc())
                .all()
            )
            for r in rows:
                custom_list.append(
                    {
                        "id": r.id,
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
        finally:
            db.close()
    except Exception:
        custom_list = list(_MEMORY_SKILLS.values())

    return builtin + custom_list


def list_all_projects_sync() -> List[Dict[str, Any]]:
    """Return all Claude Projects from PostgreSQL."""
    try:
        from app.database import SessionLocal
        from app.models import ProjectWorkspace

        db = SessionLocal()
        try:
            rows = db.query(ProjectWorkspace).order_by(ProjectWorkspace.created_at.desc()).all()
            return [
                {
                    "id": r.id,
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
        finally:
            db.close()
    except Exception:
        return list(_MEMORY_PROJECTS.values())


def get_project_by_id_sync(project_id: Optional[str]) -> Optional[Dict[str, Any]]:
    """Lookup a Claude Project by UUIDv7 ID."""
    if not project_id or not project_id.strip():
        return None
    clean_id = project_id.strip()
    for p in list_all_projects_sync():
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

        # Use a fast model or requested model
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
        # Strip any accidental <thinking>...</thinking> blocks or quotes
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


class GenerateTitleRequest(BaseModel):
    messages: List[Dict[str, Any]]
    model_id: Optional[str] = None


class EnhancePromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    model_id: Optional[str] = None


# =====================================================================
# Endpoints
# =====================================================================


@router.get("/capabilities")
async def get_capabilities(
    x_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    api_key: Optional[str] = Query(default=None),
):
    """Return models (filtered by API key permissions), tools, skills, response styles, and projects."""
    resolved_key = extract_api_key_from_headers(x_api_key, authorization, api_key)
    auth_info = verify_api_key_and_resolve_models(resolved_key, increment_usage=False)
    models = auth_info.get("models", []) if auth_info.get("valid") else []
    default_model = auth_info.get("default_model") or (models[0]["id"] if models else "claude-sonnet-4-6")

    return {
        "models": models,
        "default_model": default_model,
        "tools": get_tools_catalog(),
        "skills": list_all_skills_sync(),
        "styles": CLAUDE_RESPONSE_STYLES,
        "projects": list_all_projects_sync(),
    }


@router.get("/skills")
async def get_skills():
    """List all built-in and custom Claude skills."""
    return {"skills": list_all_skills_sync()}


@router.post("/skills")
async def create_custom_skill(req: CreateSkillRequest):
    """Create a new custom Claude skill."""
    raw_slug = req.slug.strip() if req.slug else req.name.lower().strip()
    clean_slug = re.sub(r"[^a-z0-9\-]+", "-", raw_slug).strip("-") or f"skill-{uuid7_str()[:6]}"
    new_id = uuid7_str()

    try:
        from app.database import SessionLocal
        from app.models import CustomSkill

        db = SessionLocal()
        try:
            existing = db.query(CustomSkill).filter(CustomSkill.slug == clean_slug).first()
            if existing:
                clean_slug = f"{clean_slug}-{new_id[:4]}"
            rec = CustomSkill(
                id=new_id,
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
        finally:
            db.close()
    except Exception:
        item = {
            "id": new_id,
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
async def delete_custom_skill(skill_id: str):
    """Delete a custom skill by ID."""
    if skill_id.startswith("builtin:"):
        raise HTTPException(status_code=400, detail="Built-in skills cannot be deleted.")
    try:
        from app.database import SessionLocal
        from app.models import CustomSkill

        db = SessionLocal()
        try:
            rec = db.query(CustomSkill).filter(CustomSkill.id == skill_id).first()
            if not rec:
                raise HTTPException(status_code=404, detail=f"Skill '{skill_id}' not found")
            db.delete(rec)
            db.commit()
            return {"deleted": True, "id": skill_id}
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        if skill_id in _MEMORY_SKILLS:
            del _MEMORY_SKILLS[skill_id]
            return {"deleted": True, "id": skill_id}
        raise HTTPException(status_code=404, detail=f"Skill '{skill_id}' not found")


@router.get("/projects")
async def get_projects():
    """List all Claude Projects."""
    return {"projects": list_all_projects_sync()}


@router.post("/projects")
async def create_project(req: CreateOrUpdateProjectRequest):
    """Create a new Claude Project workspace."""
    if not req.name or not req.name.strip():
        raise HTTPException(status_code=400, detail="Project name is required.")
    new_id = uuid7_str()

    resolved_instructions = (
        req.custom_instructions
        if req.custom_instructions is not None
        else (req.instructions or "")
    ).strip()

    try:
        from app.database import SessionLocal
        from app.models import ProjectWorkspace

        db = SessionLocal()
        try:
            rec = ProjectWorkspace(
                id=new_id,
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
                "name": rec.name,
                "description": rec.description or "",
                "color": rec.color,
                "icon": rec.icon,
                "custom_instructions": rec.custom_instructions or "",
                "instructions": rec.custom_instructions or "",
                "file_ids": rec.file_ids or [],
                "created_at": rec.created_at.isoformat() if rec.created_at else None,
            }
        finally:
            db.close()
    except Exception:
        item = {
            "id": new_id,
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
async def update_project(project_id: str, req: CreateOrUpdateProjectRequest):
    """Update a Claude Project's instructions, scoped files, or metadata."""
    resolved_instr = (
        req.custom_instructions
        if req.custom_instructions is not None
        else req.instructions
    )
    try:
        from app.database import SessionLocal
        from app.models import ProjectWorkspace

        db = SessionLocal()
        try:
            rec = db.query(ProjectWorkspace).filter(ProjectWorkspace.id == project_id).first()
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
                "name": rec.name,
                "description": rec.description or "",
                "color": rec.color,
                "icon": rec.icon,
                "custom_instructions": rec.custom_instructions or "",
                "instructions": rec.custom_instructions or "",
                "file_ids": rec.file_ids or [],
                "created_at": rec.created_at.isoformat() if rec.created_at else None,
            }
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        if project_id not in _MEMORY_PROJECTS:
            raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
        p = _MEMORY_PROJECTS[project_id]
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
async def delete_project(project_id: str):
    """Delete a Claude Project by UUIDv7 ID."""
    try:
        from app.database import SessionLocal
        from app.models import ProjectWorkspace

        db = SessionLocal()
        try:
            rec = db.query(ProjectWorkspace).filter(ProjectWorkspace.id == project_id).first()
            if not rec:
                raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
            db.delete(rec)
            db.commit()
            return {"deleted": True, "id": project_id}
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        if project_id in _MEMORY_PROJECTS:
            del _MEMORY_PROJECTS[project_id]
            return {"deleted": True, "id": project_id}
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")


@router.post("/chat/generate-title")
async def generate_chat_title(req: GenerateTitleRequest):
    """Generate a concise 3-6 word title for a conversation."""
    title = await generate_conversation_title_async(req.messages, model_id=req.model_id)
    return {"title": title}


@router.post("/chat/enhance-prompt")
async def enhance_user_prompt(req: EnhancePromptRequest):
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

    # Structured fallback enhancement if LLM call fails
    return {
        "enhanced_prompt": (
            f"{draft}\n\n"
            "Hãy trình bày câu trả lời rõ ràng, có cấu trúc mạch lạc, kèm ví dụ minh họa hoặc mã nguồn cụ thể nếu phù hợp."
        )
    }
