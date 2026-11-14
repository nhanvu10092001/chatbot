"""FastAPI router for Claude Capabilities, Skills, Projects, Chat Threads, AI Title Generation, and Prompt Improver."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.llm import get_llm_for_model
from app.agent.tools import get_tools_catalog
from app.auth.dependencies import get_current_user
from app.prompts import load_prompt
from app.schemas.workspace import (
    CreateOrUpdateProjectRequest,
    CreateSkillRequest,
    EnhancePromptRequest,
    GenerateTitleRequest,
    UpsertChatThreadRequest,
)
from app.services.auth_service import is_db_online
from app.services.workspace_service import (
    CLAUDE_RESPONSE_STYLES,
    _MEMORY_PROJECTS,
    _MEMORY_SKILLS,
    _MEMORY_THREADS,
    generate_conversation_title_async,
    list_all_projects_sync,
    list_all_skills_sync,
)
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.workspace_router")

router = APIRouter(prefix="/api", tags=["workspace"])


@router.get("/capabilities")
async def get_capabilities(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Return models, tools, skills, response styles, and user projects filtered strictly by user permissions."""
    from app.services.auth_service import list_all_tools_sync

    uid = str(current_user["id"])
    role = current_user.get("role") or "user"
    raw_models = current_user.get("models", [])
    models = []
    for rm in raw_models:
        if isinstance(rm, dict):
            mid = rm.get("id") or rm.get("name") or ""
            mname = rm.get("name") or rm.get("display_name") or mid
            mdisp = rm.get("display_name") or mname or mid
            models.append({
                **rm,
                "id": mid,
                "name": mname,
                "display_name": mdisp,
            })
        elif isinstance(rm, str) and rm.strip():
            models.append({"id": rm.strip(), "name": rm.strip(), "display_name": rm.strip()})

    default_model = (
        current_user.get("llm_model")
        or current_user.get("default_model")
        or (models[0]["id"] if models else "")
    )

    # 1. Filter tools from DB by user.allowed_tools
    all_db_tools = list_all_tools_sync(include_disabled=False)
    allowed_tools = current_user.get("allowed_tools") or ["*"]
    if role == "admin" or "*" in allowed_tools:
        filtered_tools = list(all_db_tools)
    else:
        allowed_tool_set = set(allowed_tools)
        filtered_tools = [
            t for t in all_db_tools
            if t["name"] in allowed_tool_set or t["id"] in allowed_tool_set
        ]

    # 1.1 Append User-Managed MCP Tools from active servers
    from app.services.mcp_service import (
        list_user_mcp_servers_db,
        serialize_mcp_server,
        slugify_server_name,
    )
    from app.database import SessionLocal

    user_mcp_servers = []
    try:
        with SessionLocal() as db_session:
            db_servers = list_user_mcp_servers_db(user_id=uid, db=db_session)
            user_mcp_servers = [serialize_mcp_server(s) for s in db_servers]
            for srv in db_servers:
                if srv.is_active:
                    srv_slug = slugify_server_name(srv.name)
                    for t in (srv.tools_cache or []):
                        if isinstance(t, dict) and t.get("name") and t.get("is_enabled", True):
                            tool_id = f"mcp__{srv_slug}__{t['name']}"
                            filtered_tools.append({
                                "id": tool_id,
                                "name": tool_id,
                                "label": f"[{srv.name}] {t['name']}",
                                "category": f"mcp_{srv.id}",
                                "category_label": f"MCP: {srv.name}",
                                "description": t.get("description") or f"MCP tool from {srv.name}",
                                "is_enabled": True,
                                "is_custom_mcp": True,
                                "mcp_server_id": srv.id,
                            })
    except Exception as mcp_err:
        logger.debug(f"Failed to query user MCP tools for capabilities: {mcp_err}")

    # 2. Filter skills by user.allowed_skills
    all_skills = list_all_skills_sync(user_id=uid)
    allowed_skills = current_user.get("allowed_skills") or ["*"]
    if role == "admin" or "*" in allowed_skills:
        filtered_skills = all_skills
    else:
        allowed_skill_set = set(allowed_skills)
        filtered_skills = [
            s for s in all_skills
            if s.get("id") in allowed_skill_set
            or s.get("slug") in allowed_skill_set
            or f"builtin:{s.get('slug')}" in allowed_skill_set
            or str(s.get("id")).removeprefix("builtin:") in allowed_skill_set
        ]

    return {
        "models": models,
        "default_model": default_model,
        "default_model_id": default_model,
        "tools": filtered_tools,
        "skills": filtered_skills,
        "styles": CLAUDE_RESPONSE_STYLES,
        "projects": list_all_projects_sync(user_id=uid),
        "mcp_servers": user_mcp_servers,
    }


@router.get("/skills")
async def get_skills(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List skills allowed for the current user."""
    uid = str(current_user["id"])
    role = current_user.get("role") or "user"
    all_skills = list_all_skills_sync(user_id=uid)
    allowed_skills = current_user.get("allowed_skills") or ["*"]
    if role == "admin" or "*" in allowed_skills:
        return {"skills": all_skills}
    allowed_skill_set = set(allowed_skills)
    filtered = [
        s for s in all_skills
        if s.get("id") in allowed_skill_set
        or s.get("slug") in allowed_skill_set
        or f"builtin:{s.get('slug')}" in allowed_skill_set
        or str(s.get("id")).removeprefix("builtin:") in allowed_skill_set
    ]
    return {"skills": filtered}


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

    if is_db_online():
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

    if is_db_online():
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

    if is_db_online():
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
    if is_db_online():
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
    if is_db_online():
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


@router.get("/chat/threads")
async def list_chat_threads(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List all chat threads belonging to the authenticated user."""
    uid = str(current_user["id"])
    if is_db_online():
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
                            "starred": bool(r.is_starred),
                            "messages": r.messages or [],
                            "updatedAt": int(r.updated_at.timestamp() * 1000) if r.updated_at else 0,
                        }
                        for r in rows
                    ]
                }
        except Exception:
            pass

    threads = [t for t in _MEMORY_THREADS.values() if t.get("user_id") == uid]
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
    resolved_starred = bool(req.starred) if req.starred is not None else bool(req.is_starred)

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread

            with SessionLocal() as db:
                rec = db.query(ChatThread).filter(ChatThread.id == clean_tid).first()
                if rec and rec.user_id != uid:
                    raise HTTPException(
                        status_code=403,
                        detail="Bạn không có quyền truy cập cuộc hội thoại này.",
                    )
                if rec:
                    rec.title = (req.title or "New Chat").strip()
                    rec.project_id = req.project_id
                    rec.is_starred = resolved_starred
                    rec.messages = req.messages or []
                    rec.updated_at = now
                else:
                    rec = ChatThread(
                        id=clean_tid,
                        user_id=uid,
                        title=(req.title or "New Chat").strip(),
                        project_id=req.project_id,
                        is_starred=resolved_starred,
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
                    "starred": bool(rec.is_starred),
                    "messages": rec.messages or [],
                    "updatedAt": int(rec.updated_at.timestamp() * 1000)
                    if rec.updated_at
                    else int(now.timestamp() * 1000),
                }
        except HTTPException:
            raise
        except Exception:
            pass

    existing = _MEMORY_THREADS.get(clean_tid)
    if existing and existing.get("user_id") != uid:
        raise HTTPException(
            status_code=403, detail="Bạn không có quyền truy cập cuộc hội thoại này."
        )

    item = {
        "id": clean_tid,
        "user_id": uid,
        "title": (req.title or "New Chat").strip(),
        "projectId": req.project_id,
        "isStarred": resolved_starred,
        "starred": resolved_starred,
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
    """Delete a conversation thread owned by the authenticated user and cascade-delete thread files via Kafka."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip()

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread, StorageFile
            from app.services.file_storage import delete_file_from_minio
            from app.services.mq_producer_service import get_mq_producer
            from app.services.thread_file_service import delete_all_thread_files

            with SessionLocal() as db:
                rec = (
                    db.query(ChatThread)
                    .filter(ChatThread.id == clean_tid, ChatThread.user_id == uid)
                    .first()
                )
                if not rec:
                    raise HTTPException(status_code=404, detail="Chat thread not found.")

                file_infos = delete_all_thread_files(clean_tid, uid, db=db)
                for fi in file_infos:
                    dispatched = False
                    try:
                        cid = get_mq_producer().send_delete_task(
                            doc_id=fi["doc_id"],
                            filename=fi["filename"],
                            minio_key=fi["minio_key"],
                            file_type=fi["file_type"],
                            thumbnail_key=fi.get("thumbnail_key"),
                        )
                        dispatched = bool(cid)
                    except Exception as mq_err:
                        logger.warning(f"Kafka delete dispatch failed for thread file {fi['doc_id']}: {mq_err}")

                    if not dispatched:
                        try:
                            delete_file_from_minio(fi["minio_key"])
                            if fi.get("thumbnail_key"):
                                delete_file_from_minio(fi["thumbnail_key"])
                            doc_row = db.query(StorageFile).filter(StorageFile.id == fi["doc_id"]).first()
                            if doc_row:
                                db.delete(doc_row)
                        except Exception as fb_err:
                            logger.warning(f"Fallback delete cleanup error for thread file {fi['doc_id']}: {fb_err}")

                db.delete(rec)
                db.commit()
                _MEMORY_THREADS.pop(clean_tid, None)
                return {
                    "deleted": True,
                    "id": clean_tid,
                    "deleted_files_count": len(file_infos),
                }
        except HTTPException:
            raise
        except Exception:
            pass

    th = _MEMORY_THREADS.get(clean_tid)
    if th and th.get("user_id") == uid:
        del _MEMORY_THREADS[clean_tid]
        return {"deleted": True, "id": clean_tid, "deleted_files_count": 0}
    raise HTTPException(status_code=404, detail="Chat thread not found.")


# ──── Thread Files API ────


@router.get("/chat/threads/{thread_id}/files")
async def list_thread_files_endpoint(
    thread_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List all files associated with a thread."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip()

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread
            from app.services.thread_file_service import MAX_FILES_PER_THREAD, list_thread_files

            with SessionLocal() as db:
                rec = db.query(ChatThread).filter(ChatThread.id == clean_tid).first()
                if rec and rec.user_id != uid:
                    raise HTTPException(
                        status_code=403,
                        detail="Bạn không có quyền truy cập cuộc hội thoại này.",
                    )
                if not rec:
                    # Brand-new client-side thread not yet persisted in DB
                    return {"files": [], "thread_id": clean_tid, "max_files": MAX_FILES_PER_THREAD}

                return {
                    "files": list_thread_files(clean_tid, db=db),
                    "thread_id": clean_tid,
                    "max_files": MAX_FILES_PER_THREAD,
                }
        except HTTPException:
            raise
        except Exception as e:
            logger.warning(f"list_thread_files_endpoint error: {e}")
            raise HTTPException(status_code=500, detail="Failed to list thread files.")

    return {"files": [], "thread_id": clean_tid, "max_files": 10}


@router.post("/chat/threads/{thread_id}/files")
async def attach_file_to_thread_endpoint(
    thread_id: str,
    req: dict,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Attach an existing global file (or same-thread file) to a thread."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip()
    file_id = str(req.get("file_id") or "").strip()
    if not file_id:
        raise HTTPException(status_code=400, detail="file_id is required.")

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.services.thread_file_service import (
                ThreadFileAccessError,
                ThreadFileLimitError,
                ThreadFileNotFoundError,
                attach_file_to_thread,
            )

            with SessionLocal() as db:
                result = attach_file_to_thread(
                    clean_tid,
                    file_id,
                    user_id=uid,
                    db=db,
                    auto_create_thread=True,
                )
                return result
        except ThreadFileAccessError as ae:
            raise HTTPException(status_code=403, detail=str(ae))
        except ThreadFileLimitError as le:
            raise HTTPException(status_code=400, detail=str(le))
        except ThreadFileNotFoundError as ne:
            raise HTTPException(status_code=404, detail=str(ne))
        except HTTPException:
            raise
        except Exception as e:
            logger.warning(f"attach_file_to_thread_endpoint error: {e}")
            raise HTTPException(status_code=500, detail="Failed to attach file to thread.")

    raise HTTPException(status_code=503, detail="Database is offline.")


@router.patch("/chat/threads/{thread_id}/files/{file_id}")
async def toggle_thread_file_endpoint(
    thread_id: str,
    file_id: str,
    req: dict,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Toggle is_active for a thread file."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip()
    is_active = req.get("is_active", True)

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread
            from app.services.thread_file_service import ThreadFileNotFoundError, toggle_thread_file

            with SessionLocal() as db:
                rec = (
                    db.query(ChatThread)
                    .filter(ChatThread.id == clean_tid, ChatThread.user_id == uid)
                    .first()
                )
                if not rec:
                    raise HTTPException(status_code=404, detail="Chat thread not found.")

                result = toggle_thread_file(clean_tid, file_id.strip(), bool(is_active), db=db)
                return result
        except HTTPException:
            raise
        except (ThreadFileNotFoundError, ValueError) as ve:
            raise HTTPException(status_code=404, detail=str(ve))
        except Exception as e:
            logger.warning(f"toggle_thread_file_endpoint error: {e}")
            raise HTTPException(status_code=500, detail="Failed to toggle thread file.")

    raise HTTPException(status_code=503, detail="Database is offline.")


@router.delete("/chat/threads/{thread_id}/files/{file_id}")
async def detach_thread_file_endpoint(
    thread_id: str,
    file_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Detach a file from a thread (and delete underlying storage via Kafka if thread-scoped)."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip()
    clean_fid = file_id.strip()

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import ChatThread, StorageFile
            from app.services.file_storage import delete_file_from_minio
            from app.services.mq_producer_service import get_mq_producer
            from app.services.thread_file_service import remove_file_from_thread

            with SessionLocal() as db:
                rec = (
                    db.query(ChatThread)
                    .filter(ChatThread.id == clean_tid, ChatThread.user_id == uid)
                    .first()
                )
                if not rec:
                    raise HTTPException(status_code=404, detail="Chat thread not found.")

                removed, delete_info = remove_file_from_thread(
                    clean_tid,
                    clean_fid,
                    user_id=uid,
                    db=db,
                )
                if not removed:
                    raise HTTPException(status_code=404, detail="Thread file association not found.")

                if delete_info:
                    dispatched = False
                    try:
                        cid = get_mq_producer().send_delete_task(
                            doc_id=delete_info["doc_id"],
                            filename=delete_info["filename"],
                            minio_key=delete_info["minio_key"],
                            file_type=delete_info["file_type"],
                            thumbnail_key=delete_info.get("thumbnail_key"),
                        )
                        dispatched = bool(cid)
                    except Exception as mq_err:
                        logger.warning(f"Kafka delete dispatch failed for removed thread file {clean_fid}: {mq_err}")

                    if not dispatched:
                        try:
                            delete_file_from_minio(delete_info["minio_key"])
                            if delete_info.get("thumbnail_key"):
                                delete_file_from_minio(delete_info["thumbnail_key"])
                            doc_row = db.query(StorageFile).filter(StorageFile.id == delete_info["doc_id"]).first()
                            if doc_row:
                                db.delete(doc_row)
                                db.commit()
                        except Exception as fb_err:
                            logger.warning(f"Fallback delete cleanup error for {clean_fid}: {fb_err}")

                return {
                    "detached": True,
                    "deleted_storage": bool(delete_info),
                    "thread_id": clean_tid,
                    "file_id": clean_fid,
                }
        except HTTPException:
            raise
        except Exception as e:
            logger.warning(f"detach_thread_file_endpoint error: {e}")
            raise HTTPException(status_code=500, detail="Failed to detach thread file.")

    raise HTTPException(status_code=503, detail="Database is offline.")


@router.post("/chat/generate-title")
async def generate_chat_title(
    req: GenerateTitleRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Generate a concise 3-6 word title for a conversation using user's LLM."""
    uid = str(current_user["id"])
    title = await generate_conversation_title_async(req.messages, model_id=req.model_id, user_id=uid)
    return {"title": title}


@router.post("/chat/enhance-prompt")
async def enhance_user_prompt(
    req: EnhancePromptRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Improve and structure a user's draft prompt using the user's active LLM model."""
    draft = (req.prompt or "").strip()
    if not draft:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    uid = str(current_user["id"])
    try:
        sys_prompt = load_prompt("prompt_improver.md")
        llm = get_llm_for_model(model_id=req.model_id, temperature=0.4, user_id=uid)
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
