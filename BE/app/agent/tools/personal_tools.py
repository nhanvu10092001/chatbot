"""Agent tools for Persistent User Memory, Daily Task Management, and Daily Briefing."""

import asyncio
import json
from typing import List, Optional

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.agent.tools.calculator_tool import (
    PythonCalculatorInput,
    python_calculator,
    python_calculator_async,
)
from app.agent.tools.sandbox_tools import get_execute_python_tool
from app.agent.tools.web_tools import (
    GetCurrentTimeInput,
    GetWeatherInput,
    ReadWebpageInput,
    SearchWebInput,
    YouTubeTranscriptInput,
    _fetch_weather_async,
    get_current_time,
    get_current_time_async,
    get_weather,
    get_weather_async,
    get_youtube_transcript,
    get_youtube_transcript_async,
    read_webpage,
    read_webpage_async,
    search_web,
    search_web_async,
)
from app.services.memory_service import (
    delete_user_memory,
    list_active_tasks,
    manage_task,
    save_user_memory,
    search_user_memories,
)


class SaveMemoryInput(BaseModel):
    """Input schema for saving a long-term memory about the user."""

    content: str = Field(
        description=(
            "Concise, self-contained fact, preference, ongoing project detail, or personal note about the user "
            "(e.g., 'User prefers Python and FastAPI for backend projects', 'User is building a Daily AI Agent')."
        )
    )
    category: str = Field(
        default="fact",
        description="Memory category: 'preference', 'fact', 'project', 'contact', or 'note'.",
    )
    importance: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Importance score from 1 (minor note) to 5 (core user identity/preference).",
    )


class SearchMemoriesInput(BaseModel):
    """Input schema for searching persistent user memories."""

    query: Optional[str] = Field(
        default=None,
        description="Optional keyword or phrase to search in saved memories. Leave empty to list top memories.",
    )
    category: Optional[str] = Field(
        default=None,
        description="Optional category filter: 'preference', 'fact', 'project', 'contact', or 'note'.",
    )
    limit: int = Field(default=15, ge=1, le=50, description="Maximum number of memories to return.")


class DeleteMemoryInput(BaseModel):
    """Input schema for deleting a persistent user memory by ID."""

    memory_id: str = Field(description="Exact UUIDv7 `id` of the memory to delete.")


class ManageDailyTasksInput(BaseModel):
    """Input schema for managing personal daily tasks, to-dos, and reminders."""

    action: str = Field(
        default="list",
        description="Action to perform: 'list', 'add', 'update', 'complete', or 'delete'.",
    )
    title: Optional[str] = Field(
        default=None,
        description="Task title (required when `action='add'`, optional when `action='update'`).",
    )
    description: Optional[str] = Field(
        default=None,
        description="Optional detailed notes or context for the task.",
    )
    task_id: Optional[str] = Field(
        default=None,
        description="UUIDv7 `id` of the task (required for 'update', 'complete', or 'delete').",
    )
    status: Optional[str] = Field(
        default=None,
        description="Task status: 'todo', 'in_progress', or 'done'. Also used as an optional filter when `action='list'`.",
    )
    priority: str = Field(
        default="medium",
        description="Task priority: 'low', 'medium', or 'high' (default: 'medium').",
    )
    due_date: Optional[str] = Field(
        default=None,
        description="Optional due date or time (e.g., '2026-11-05 16:00', 'Tomorrow 9am').",
    )


class DailyBriefingInput(BaseModel):
    """Input schema for generating a comprehensive daily briefing."""

    city: str = Field(
        default="Ho Chi Minh City",
        description="City for the live weather forecast in the daily briefing (default: 'Ho Chi Minh City').",
    )
    timezone_str: str = Field(
        default="Asia/Ho_Chi_Minh",
        description="Timezone for the current date and schedule (default: 'Asia/Ho_Chi_Minh').",
    )


def _extract_user_id(config: Optional[RunnableConfig]) -> Optional[str]:
    if config and isinstance(config, dict):
        uid = config.get("configurable", {}).get("user_id")
        if uid and str(uid).strip():
            return str(uid).strip()
    return None


def save_memory_tool_fn(
    content: str,
    category: str = "fact",
    importance: int = 3,
    config: RunnableConfig = None,
) -> str:
    try:
        uid = _extract_user_id(config)
        rec = save_user_memory(content=content, category=category, importance=importance, user_id=uid)
        return json.dumps({"status": "saved", "memory": rec}, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": f"Failed to save memory: {str(e)}"}, ensure_ascii=False)


async def save_memory_tool_async(
    content: str,
    category: str = "fact",
    importance: int = 3,
    config: RunnableConfig = None,
) -> str:
    return await asyncio.to_thread(save_memory_tool_fn, content, category, importance, config)


def search_memories_tool_fn(
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 15,
    config: RunnableConfig = None,
) -> str:
    uid = _extract_user_id(config)
    memories = search_user_memories(query=query, category=category, limit=limit, user_id=uid)
    return json.dumps(
        {"count": len(memories), "memories": memories},
        ensure_ascii=False,
        indent=2,
    )


async def search_memories_tool_async(
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 15,
    config: RunnableConfig = None,
) -> str:
    return await asyncio.to_thread(search_memories_tool_fn, query, category, limit, config)


def delete_memory_tool_fn(
    memory_id: str,
    config: RunnableConfig = None,
) -> str:
    uid = _extract_user_id(config)
    deleted = delete_user_memory(memory_id=memory_id, user_id=uid)
    return json.dumps({"deleted": deleted, "memory_id": memory_id}, ensure_ascii=False)


async def delete_memory_tool_async(
    memory_id: str,
    config: RunnableConfig = None,
) -> str:
    return await asyncio.to_thread(delete_memory_tool_fn, memory_id, config)


def manage_daily_tasks_fn(
    action: str = "list",
    title: Optional[str] = None,
    description: Optional[str] = None,
    task_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: str = "medium",
    due_date: Optional[str] = None,
    config: RunnableConfig = None,
) -> str:
    try:
        uid = _extract_user_id(config)
        res = manage_task(
            action=action,
            title=title,
            description=description,
            task_id=task_id,
            status=status,
            priority=priority,
            due_date=due_date,
            user_id=uid,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


async def manage_daily_tasks_async(
    action: str = "list",
    title: Optional[str] = None,
    description: Optional[str] = None,
    task_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: str = "medium",
    due_date: Optional[str] = None,
    config: RunnableConfig = None,
) -> str:
    return await asyncio.to_thread(
        manage_daily_tasks_fn,
        action,
        title,
        description,
        task_id,
        status,
        priority,
        due_date,
        config,
    )


async def generate_daily_briefing_async(
    city: str = "Ho Chi Minh City",
    timezone_str: str = "Asia/Ho_Chi_Minh",
    config: RunnableConfig = None,
) -> str:
    uid = _extract_user_id(config)
    time_info = json.loads(get_current_time(timezone_str=timezone_str))
    weather_info = await _fetch_weather_async(city=city)
    tasks = await asyncio.to_thread(list_active_tasks, None, 25, uid)
    pending_tasks = [t for t in tasks if t.get("status") in ("todo", "in_progress")]
    completed_tasks = [t for t in tasks if t.get("status") == "done"]
    memories = await asyncio.to_thread(search_user_memories, None, None, 10, uid)

    briefing = {
        "current_time": time_info,
        "weather": weather_info,
        "tasks_summary": {
            "pending_count": len(pending_tasks),
            "completed_count": len(completed_tasks),
            "pending_tasks": pending_tasks,
        },
        "user_memories": memories,
    }
    return json.dumps(briefing, ensure_ascii=False, indent=2)


def generate_daily_briefing(
    city: str = "Ho Chi Minh City",
    timezone_str: str = "Asia/Ho_Chi_Minh",
    config: RunnableConfig = None,
) -> str:
    return asyncio.run(generate_daily_briefing_async(city=city, timezone_str=timezone_str, config=config))


def get_daily_agent_tools() -> List[StructuredTool]:
    """Return the complete suite of Daily Personal Agent tools."""
    return [
        StructuredTool.from_function(
            func=get_current_time,
            coroutine=get_current_time_async,
            name="get_current_time",
            description=(
                "Get the current date, time, day of week, week number, and ISO timestamp in any timezone "
                "(defaults to 'Asia/Ho_Chi_Minh'). Use whenever the user asks about the time, date, or schedule."
            ),
            args_schema=GetCurrentTimeInput,
        ),
        StructuredTool.from_function(
            func=get_weather,
            coroutine=get_weather_async,
            name="get_weather",
            description=(
                "Get live weather conditions (temperature, feels-like, humidity, wind) and 3-day forecast for any city. "
                "Works out-of-the-box with Open-Meteo or WeatherAPI."
            ),
            args_schema=GetWeatherInput,
        ),
        StructuredTool.from_function(
            func=search_web,
            coroutine=search_web_async,
            name="search_web",
            description=(
                "Search the live web for current events, news, real-time facts, technical documentation, or external information "
                "via Brave Search, Tavily, DuckDuckGo, or Wikipedia. Do NOT use for general knowledge you already know or for searching uploaded workspace files."
            ),
            args_schema=SearchWebInput,
        ),
        StructuredTool.from_function(
            func=read_webpage,
            coroutine=read_webpage_async,
            name="read_webpage",
            description=(
                "Fetch and read the clean Markdown/text content of any HTTP/HTTPS webpage or article URL using Crawl4AI (headless browser "
                "with dynamic JS rendering) or Jina Reader. Handles SPAs and complex web pages."
            ),
            args_schema=ReadWebpageInput,
        ),
        StructuredTool.from_function(
            func=get_youtube_transcript,
            coroutine=get_youtube_transcript_async,
            name="get_youtube_transcript",
            description=(
                "Extract the transcript/subtitles and video metadata from a YouTube video URL or 11-character video ID "
                "to summarize or answer questions about the video."
            ),
            args_schema=YouTubeTranscriptInput,
        ),
        StructuredTool.from_function(
            func=python_calculator,
            coroutine=python_calculator_async,
            name="python_calculator",
            description=(
                "Execute safe Python math, financial calculations, unit conversions, date arithmetic, or statistical analysis "
                "using `math`, `statistics`, `datetime`, `Decimal`, `Fraction`, `json`, and `re`."
            ),
            args_schema=PythonCalculatorInput,
        ),
        get_execute_python_tool(),
        StructuredTool.from_function(
            func=save_memory_tool_fn,
            coroutine=save_memory_tool_async,
            name="save_memory",
            description=(
                "Save an important long-term fact, user preference, ongoing project detail, or personal note to persistent memory "
                "so you remember it across future conversations. Call proactively when the user shares lasting personal info or says 'Remember that...'."
            ),
            args_schema=SaveMemoryInput,
        ),
        StructuredTool.from_function(
            func=search_memories_tool_fn,
            coroutine=search_memories_tool_async,
            name="search_memories",
            description=(
                "Search or list saved persistent user memories (preferences, facts, projects, contacts, notes) from PostgreSQL."
            ),
            args_schema=SearchMemoriesInput,
        ),
        StructuredTool.from_function(
            func=delete_memory_tool_fn,
            coroutine=delete_memory_tool_async,
            name="delete_memory",
            description="Delete an outdated or incorrect persistent user memory by its UUIDv7 `memory_id`.",
            args_schema=DeleteMemoryInput,
        ),
        StructuredTool.from_function(
            func=manage_daily_tasks_fn,
            coroutine=manage_daily_tasks_async,
            name="manage_daily_tasks",
            description=(
                "Manage the user's personal daily tasks, to-do list, and reminders (`action` in ['list', 'add', 'update', 'complete', 'delete'])."
            ),
            args_schema=ManageDailyTasksInput,
        ),
        StructuredTool.from_function(
            func=generate_daily_briefing,
            coroutine=generate_daily_briefing_async,
            name="generate_daily_briefing",
            description=(
                "Compile a complete Morning/Daily Briefing in one call: current local date/time, live weather + 3-day forecast, "
                "pending daily tasks/reminders, and saved user memories."
            ),
            args_schema=DailyBriefingInput,
        ),
    ]
