"""FastAPI router for Persistent User Memories and Daily Tasks CRUD endpoints."""

from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.memory_service import (
    delete_user_memory,
    list_active_tasks,
    manage_task,
    save_user_memory,
    search_user_memories,
)

router = APIRouter(prefix="/api", tags=["daily_agent"])


class CreateMemoryRequest(BaseModel):
    content: str = Field(..., description="Memory content to persist")
    category: str = Field(default="fact", description="preference | fact | project | contact | note")
    importance: int = Field(default=3, ge=1, le=5)


class CreateOrUpdateTaskRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = Field(default="todo", description="todo | in_progress | done")
    priority: str = Field(default="medium", description="low | medium | high")
    due_date: Optional[str] = None


@router.get("/memories")
async def get_memories(
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 25,
):
    """List or search persistent user memories."""
    memories = search_user_memories(query=query, category=category, limit=limit)
    return {"count": len(memories), "memories": memories}


@router.post("/memories")
async def create_memory(req: CreateMemoryRequest):
    """Save a new persistent user memory."""
    try:
        record = save_user_memory(
            content=req.content,
            category=req.category,
            importance=req.importance,
        )
        return record
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/memories/{memory_id}")
async def remove_memory(memory_id: str):
    """Delete a saved user memory by UUIDv7 memory_id."""
    deleted = delete_user_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Memory '{memory_id}' not found")
    return {"deleted": True, "id": memory_id}


@router.get("/tasks")
async def get_tasks(status: Optional[str] = None, limit: int = 50):
    """List personal daily tasks."""
    tasks = list_active_tasks(status_filter=status, limit=limit)
    return {"count": len(tasks), "tasks": tasks}


@router.post("/tasks")
async def create_task(req: CreateOrUpdateTaskRequest):
    """Create a new personal daily task."""
    try:
        return manage_task(
            action="add",
            title=req.title,
            description=req.description,
            status=req.status,
            priority=req.priority,
            due_date=req.due_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/tasks/{task_id}")
async def update_existing_task(task_id: str, req: CreateOrUpdateTaskRequest):
    """Update or complete an existing daily task by UUIDv7 task_id."""
    try:
        return manage_task(
            action="update",
            task_id=task_id,
            title=req.title,
            description=req.description,
            status=req.status,
            priority=req.priority,
            due_date=req.due_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/tasks/{task_id}")
async def remove_task(task_id: str):
    """Delete a daily task by UUIDv7 task_id."""
    res = manage_task(action="delete", task_id=task_id)
    if not res.get("deleted"):
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found")
    return res
