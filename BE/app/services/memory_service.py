"""Service for managing persistent long-term User Memories and Daily Tasks (UUIDv7 PK, Multi-Tenant user_id)."""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import or_

from app.utils.uuid7 import uuid7_str

from app.const import (
    ALLOWED_MEMORY_CATEGORIES as _ALLOWED_CATEGORIES,
    ALLOWED_TASK_PRIORITIES as _ALLOWED_PRIORITIES,
    ALLOWED_TASK_STATUSES as _ALLOWED_STATUSES,
)

logger = logging.getLogger("BE.services.memory_service")

# In-memory fallback stores if PostgreSQL is offline during local unit tests
_FALLBACK_MEMORIES: Dict[str, Dict[str, Any]] = {}
_FALLBACK_TASKS: Dict[str, Dict[str, Any]] = {}
_TABLES_INITIALIZED = False
_POSTGRES_AVAILABLE: Optional[bool] = None


def _is_postgres_available() -> bool:
    """Fast TCP reachability check and one-time table creation so offline unit tests don't block on socket timeouts."""
    global _TABLES_INITIALIZED, _POSTGRES_AVAILABLE
    if _POSTGRES_AVAILABLE is False:
        return False
    if _TABLES_INITIALIZED and _POSTGRES_AVAILABLE is True:
        return True

    import socket
    from app.config import settings

    try:
        with socket.create_connection((settings.pg_host, int(settings.pg_port)), timeout=1.0):
            pass
    except Exception as e:
        logger.debug(f"Postgres socket ({settings.pg_host}:{settings.pg_port}) not reachable, using in-memory store: {e}")
        _POSTGRES_AVAILABLE = False
        return False

    try:
        from app.database import Base, engine
        import app.models  # noqa: F401
        Base.metadata.create_all(bind=engine, checkfirst=True)
        _TABLES_INITIALIZED = True
        _POSTGRES_AVAILABLE = True
        return True
    except Exception as e:
        logger.debug(f"Could not ensure memory/task tables in Postgres (using fallback): {e}")
        _POSTGRES_AVAILABLE = False
        return False


def _ensure_tables() -> None:
    if not _is_postgres_available():
        raise RuntimeError("PostgreSQL is offline; using in-memory store.")


def _memory_to_dict(m: Any) -> Dict[str, Any]:
    if isinstance(m, dict):
        return dict(m)
    return {
        "id": m.id,
        "user_id": getattr(m, "user_id", None),
        "category": m.category,
        "content": m.content,
        "importance": m.importance,
        "created_at": m.created_at.isoformat() if getattr(m, "created_at", None) else None,
        "updated_at": m.updated_at.isoformat() if getattr(m, "updated_at", None) else None,
    }


def _task_to_dict(t: Any) -> Dict[str, Any]:
    if isinstance(t, dict):
        return dict(t)
    return {
        "id": t.id,
        "user_id": getattr(t, "user_id", None),
        "title": t.title,
        "description": t.description or "",
        "status": t.status,
        "priority": t.priority,
        "due_date": t.due_date,
        "created_at": t.created_at.isoformat() if getattr(t, "created_at", None) else None,
        "updated_at": t.updated_at.isoformat() if getattr(t, "updated_at", None) else None,
    }


def save_user_memory(
    content: str,
    category: str = "fact",
    importance: int = 3,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Save or update a persistent user memory in PostgreSQL (with per-user deduplication)."""
    clean_content = (content or "").strip()
    if not clean_content:
        raise ValueError("Memory content cannot be empty.")

    norm_cat = (category or "fact").strip().lower()
    if norm_cat not in _ALLOWED_CATEGORIES:
        norm_cat = "fact"
    clamped_imp = max(1, min(5, int(importance or 3)))
    clean_uid = (user_id or "").strip() or None

    try:
        _ensure_tables()
        from app.database import SessionLocal
        from app.models import UserMemory

        with SessionLocal() as db:
            q = db.query(UserMemory).filter(UserMemory.content.ilike(clean_content))
            if clean_uid:
                q = q.filter(UserMemory.user_id == clean_uid)
            existing = q.first()
            if existing:
                existing.category = norm_cat
                existing.importance = max(existing.importance, clamped_imp)
                existing.updated_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(existing)
                return {**_memory_to_dict(existing), "deduplicated": True}

            record = UserMemory(
                id=uuid7_str(),
                user_id=clean_uid,
                category=norm_cat,
                content=clean_content,
                importance=clamped_imp,
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            return _memory_to_dict(record)
    except Exception as e:
        logger.warning(f"Postgres unavailable for save_user_memory, using in-memory store: {e}")
        for existing_mem in _FALLBACK_MEMORIES.values():
            if (
                existing_mem["content"].lower() == clean_content.lower()
                and existing_mem.get("user_id") == clean_uid
            ):
                existing_mem["category"] = norm_cat
                existing_mem["importance"] = max(existing_mem["importance"], clamped_imp)
                existing_mem["updated_at"] = datetime.now(timezone.utc).isoformat()
                return {**existing_mem, "deduplicated": True}

        now_iso = datetime.now(timezone.utc).isoformat()
        mem_id = uuid7_str()
        rec = {
            "id": mem_id,
            "user_id": clean_uid,
            "category": norm_cat,
            "content": clean_content,
            "importance": clamped_imp,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        _FALLBACK_MEMORIES[mem_id] = rec
        return rec


def search_user_memories(
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 15,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Search or list saved user memories ordered by importance and recency, scoped by user_id."""
    clean_q = (query or "").strip()
    norm_cat = (category or "").strip().lower() if category else None
    clamped_limit = max(1, min(50, int(limit or 15)))
    clean_uid = (user_id or "").strip() or None

    try:
        _ensure_tables()
        from app.database import SessionLocal
        from app.models import UserMemory

        with SessionLocal() as db:
            q = db.query(UserMemory)
            if clean_uid:
                q = q.filter(UserMemory.user_id == clean_uid)
            if norm_cat and norm_cat in _ALLOWED_CATEGORIES:
                q = q.filter(UserMemory.category == norm_cat)
            if clean_q:
                tokens = [t.strip() for t in clean_q.split() if len(t.strip()) >= 2]
                if tokens:
                    q = q.filter(
                        or_(
                            UserMemory.content.ilike(f"%{clean_q}%"),
                            *[UserMemory.content.ilike(f"%{tok}%") for tok in tokens[:5]],
                        )
                    )
                else:
                    q = q.filter(UserMemory.content.ilike(f"%{clean_q}%"))

            rows = (
                q.order_by(UserMemory.importance.desc(), UserMemory.updated_at.desc())
                .limit(clamped_limit)
                .all()
            )
            return [_memory_to_dict(r) for r in rows]
    except Exception as e:
        logger.debug(f"Postgres unavailable for search_user_memories, using fallback: {e}")
        items = list(_FALLBACK_MEMORIES.values())
        if clean_uid:
            items = [m for m in items if m.get("user_id") == clean_uid]
        if norm_cat and norm_cat in _ALLOWED_CATEGORIES:
            items = [m for m in items if m["category"] == norm_cat]
        if clean_q:
            q_lower = clean_q.lower()
            tokens = [t.lower() for t in clean_q.split() if len(t) >= 2]
            items = [
                m
                for m in items
                if q_lower in m["content"].lower()
                or any(tok in m["content"].lower() for tok in tokens)
            ]
        items.sort(key=lambda m: (m.get("importance", 3), m.get("updated_at") or ""), reverse=True)
        return items[:clamped_limit]


def delete_user_memory(memory_id: str, user_id: Optional[str] = None) -> bool:
    """Delete a user memory by its UUIDv7 ID, enforcing user_id ownership when provided."""
    clean_id = (memory_id or "").strip()
    if not clean_id:
        return False
    clean_uid = (user_id or "").strip() or None

    try:
        _ensure_tables()
        from app.database import SessionLocal
        from app.models import UserMemory

        with SessionLocal() as db:
            q = db.query(UserMemory).filter(UserMemory.id == clean_id)
            if clean_uid:
                q = q.filter(UserMemory.user_id == clean_uid)
            rec = q.first()
            if not rec:
                fb = _FALLBACK_MEMORIES.get(clean_id)
                if fb and (not clean_uid or fb.get("user_id") == clean_uid):
                    del _FALLBACK_MEMORIES[clean_id]
                    return True
                return False
            db.delete(rec)
            db.commit()
            _FALLBACK_MEMORIES.pop(clean_id, None)
            return True
    except Exception as e:
        logger.debug(f"Postgres unavailable for delete_user_memory: {e}")
        fb = _FALLBACK_MEMORIES.get(clean_id)
        if fb and (not clean_uid or fb.get("user_id") == clean_uid):
            del _FALLBACK_MEMORIES[clean_id]
            return True
        return False


def get_core_memory_prompt_block(limit: int = 12, user_id: Optional[str] = None) -> str:
    """Build a compact core user memory profile block for dynamic prompt injection."""
    memories = search_user_memories(limit=limit, user_id=user_id)
    if not memories:
        return "No saved user memories yet."

    lines = []
    for m in memories:
        cat = m.get("category", "fact").upper()
        imp = m.get("importance", 3)
        lines.append(f"- [{cat} | importance={imp}/5 | id={m['id']}] {m['content']}")
    return "\n".join(lines)


def manage_task(
    action: str,
    title: Optional[str] = None,
    description: Optional[str] = None,
    task_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: str = "medium",
    due_date: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create, list, update, complete, or delete daily tasks scoped to user_id."""
    act = (action or "list").strip().lower()
    clean_uid = (user_id or "").strip() or None

    if act == "list":
        tasks = list_active_tasks(status_filter=status, limit=30, user_id=clean_uid)
        return {"action": "list", "count": len(tasks), "tasks": tasks}

    if act in ("add", "create"):
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Task `title` is required when adding a task.")
        norm_prio = (priority or "medium").strip().lower()
        if norm_prio not in _ALLOWED_PRIORITIES:
            norm_prio = "medium"
        norm_status = (status or "todo").strip().lower()
        if norm_status not in _ALLOWED_STATUSES:
            norm_status = "todo"

        try:
            _ensure_tables()
            from app.database import SessionLocal
            from app.models import DailyTask

            with SessionLocal() as db:
                rec = DailyTask(
                    id=uuid7_str(),
                    user_id=clean_uid,
                    title=clean_title,
                    description=(description or "").strip() or None,
                    status=norm_status,
                    priority=norm_prio,
                    due_date=(due_date or "").strip() or None,
                )
                db.add(rec)
                db.commit()
                db.refresh(rec)
                return {"action": "add", "task": _task_to_dict(rec)}
        except Exception as e:
            logger.warning(f"Postgres unavailable for add task, using fallback: {e}")
            now_iso = datetime.now(timezone.utc).isoformat()
            tid = uuid7_str()
            t_dict = {
                "id": tid,
                "user_id": clean_uid,
                "title": clean_title,
                "description": (description or "").strip(),
                "status": norm_status,
                "priority": norm_prio,
                "due_date": (due_date or "").strip() or None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            _FALLBACK_TASKS[tid] = t_dict
            return {"action": "add", "task": t_dict}

    if act in ("complete", "done", "update"):
        clean_id = (task_id or "").strip()
        if not clean_id:
            raise ValueError("`task_id` (UUIDv7) is required to update or complete a task.")
        target_status = "done" if act in ("complete", "done") else (status or "").strip().lower()

        try:
            _ensure_tables()
            from app.database import SessionLocal
            from app.models import DailyTask

            with SessionLocal() as db:
                q = db.query(DailyTask).filter(DailyTask.id == clean_id)
                if clean_uid:
                    q = q.filter(DailyTask.user_id == clean_uid)
                rec = q.first()
                if not rec:
                    fb = _FALLBACK_TASKS.get(clean_id)
                    if fb and (not clean_uid or fb.get("user_id") == clean_uid):
                        if title:
                            fb["title"] = title.strip()
                        if description is not None:
                            fb["description"] = description.strip()
                        if target_status in _ALLOWED_STATUSES:
                            fb["status"] = target_status
                        if priority and priority.lower() in _ALLOWED_PRIORITIES:
                            fb["priority"] = priority.lower()
                        if due_date is not None:
                            fb["due_date"] = due_date.strip() or None
                        fb["updated_at"] = datetime.now(timezone.utc).isoformat()
                        return {"action": act, "task": fb}
                    raise ValueError(f"Task '{clean_id}' not found.")

                if title:
                    rec.title = title.strip()
                if description is not None:
                    rec.description = description.strip() or None
                if target_status and target_status in _ALLOWED_STATUSES:
                    rec.status = target_status
                if priority and priority.strip().lower() in _ALLOWED_PRIORITIES:
                    rec.priority = priority.strip().lower()
                if due_date is not None:
                    rec.due_date = due_date.strip() or None
                rec.updated_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(rec)
                return {"action": act, "task": _task_to_dict(rec)}
        except ValueError:
            raise
        except Exception as e:
            logger.warning(f"Postgres unavailable for update task, using fallback: {e}")
            fb = _FALLBACK_TASKS.get(clean_id)
            if not fb or (clean_uid and fb.get("user_id") != clean_uid):
                raise ValueError(f"Task '{clean_id}' not found.")
            if title:
                fb["title"] = title.strip()
            if description is not None:
                fb["description"] = description.strip()
            if target_status in _ALLOWED_STATUSES:
                fb["status"] = target_status
            if priority and priority.lower() in _ALLOWED_PRIORITIES:
                fb["priority"] = priority.lower()
            if due_date is not None:
                fb["due_date"] = due_date.strip() or None
            fb["updated_at"] = datetime.now(timezone.utc).isoformat()
            return {"action": act, "task": fb}

    if act == "delete":
        clean_id = (task_id or "").strip()
        if not clean_id:
            raise ValueError("`task_id` (UUIDv7) is required to delete a task.")
        try:
            _ensure_tables()
            from app.database import SessionLocal
            from app.models import DailyTask

            with SessionLocal() as db:
                q = db.query(DailyTask).filter(DailyTask.id == clean_id)
                if clean_uid:
                    q = q.filter(DailyTask.user_id == clean_uid)
                rec = q.first()
                if not rec:
                    fb = _FALLBACK_TASKS.get(clean_id)
                    if fb and (not clean_uid or fb.get("user_id") == clean_uid):
                        del _FALLBACK_TASKS[clean_id]
                        return {"action": "delete", "deleted": True, "task_id": clean_id}
                    return {"action": "delete", "deleted": False, "task_id": clean_id}
                db.delete(rec)
                db.commit()
                _FALLBACK_TASKS.pop(clean_id, None)
                return {"action": "delete", "deleted": True, "task_id": clean_id}
        except Exception:
            fb = _FALLBACK_TASKS.get(clean_id)
            if fb and (not clean_uid or fb.get("user_id") == clean_uid):
                del _FALLBACK_TASKS[clean_id]
                return {"action": "delete", "deleted": True, "task_id": clean_id}
            return {"action": "delete", "deleted": False, "task_id": clean_id}

    raise ValueError(f"Unsupported task action '{action}'. Use 'list', 'add', 'update', 'complete', or 'delete'.")


def list_active_tasks(
    status_filter: Optional[str] = None,
    limit: int = 25,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List daily tasks filtered optionally by status and user_id."""
    norm_status = (status_filter or "").strip().lower() if status_filter else None
    clamped_limit = max(1, min(100, int(limit or 25)))
    clean_uid = (user_id or "").strip() or None

    try:
        _ensure_tables()
        from app.database import SessionLocal
        from app.models import DailyTask

        with SessionLocal() as db:
            q = db.query(DailyTask)
            if clean_uid:
                q = q.filter(DailyTask.user_id == clean_uid)
            if norm_status and norm_status in _ALLOWED_STATUSES:
                q = q.filter(DailyTask.status == norm_status)
            rows = q.order_by(DailyTask.created_at.desc()).limit(clamped_limit).all()
            return [_task_to_dict(r) for r in rows]
    except Exception as e:
        logger.debug(f"Postgres unavailable for list_active_tasks, using fallback: {e}")
        items = list(_FALLBACK_TASKS.values())
        if clean_uid:
            items = [t for t in items if t.get("user_id") == clean_uid]
        if norm_status and norm_status in _ALLOWED_STATUSES:
            items = [t for t in items if t["status"] == norm_status]
        items.sort(key=lambda t: t.get("created_at") or "", reverse=True)
        return items[:clamped_limit]


def get_pending_tasks_summary(limit: int = 8, user_id: Optional[str] = None) -> str:
    """Format pending ('todo' or 'in_progress') tasks for dynamic context injection."""
    all_tasks = list_active_tasks(limit=30, user_id=user_id)
    pending = [t for t in all_tasks if t.get("status") in ("todo", "in_progress")][:limit]
    if not pending:
        return "No pending tasks."
    lines = []
    for t in pending:
        due = f" | due: {t['due_date']}" if t.get("due_date") else ""
        lines.append(
            f"- [{t['status'].upper()} | priority={t['priority']} | id={t['id']}{due}] {t['title']}"
        )
    return "\n".join(lines)
