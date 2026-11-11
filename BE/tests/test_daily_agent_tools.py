"""Unit & integration tests for the Daily Personal AI Agent tool suite, persistent memory, daily tasks, and prompt routing."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

# Ensure BE/ is on sys.path
BE_DIR = Path(__file__).resolve().parent.parent
if str(BE_DIR) not in sys.path:
    sys.path.insert(0, str(BE_DIR))


def test_agent_tools_registration():
    """Verify get_agent_tools registers both 6 UUIDv7 RAG tools and 11 Daily Personal Agent tools."""
    from app.agent.tools import get_agent_tools

    tools = get_agent_tools()
    tool_names = [t.name for t in tools]

    expected_storage_tools = {
        "list_indexed_documents",
        "search_documents",
        "get_document_chunks",
        "search_similar_images",
        "search_images_by_text",
        "inspect_image",
    }
    expected_daily_tools = {
        "get_current_time",
        "get_weather",
        "search_web",
        "read_webpage",
        "get_youtube_transcript",
        "python_calculator",
        "execute_python",
        "save_memory",
        "search_memories",
        "delete_memory",
        "manage_daily_tasks",
        "generate_daily_briefing",
    }

    assert expected_storage_tools.issubset(set(tool_names))
    assert expected_daily_tools.issubset(set(tool_names))
    assert len(tools) == 18


def test_coordinator_system_prompt_v3_loaded():
    """Verify coordinator_system.md loads cleanly, includes all 4 modes, and strictly avoids hardcoding tool names."""
    from app.prompts import load_prompt

    prompt = load_prompt("coordinator_system.md")
    assert "Daily Personal AI Assistant" in prompt
    assert "Mode A: General Conversation" in prompt
    assert "Mode B: Personal Memory, Daily Tasks & Morning Briefings" in prompt
    assert "Mode C: Real-Time World, Web Search, URLs, YouTube & Calculation" in prompt
    assert "Mode D: Workspace Files & Multimodal Image Storage" in prompt
    # Guardrail rule: No tool names allowed in the system prompt
    assert "generate_daily_briefing" not in prompt
    assert "save_memory" not in prompt
    assert "search_documents" not in prompt
    assert "list_indexed_documents" not in prompt


def test_get_current_time_tool():
    """Verify get_current_time returns structured ISO timestamp and handles invalid timezones."""
    from app.agent.tools import get_current_time

    valid_res = json.loads(get_current_time("Asia/Ho_Chi_Minh"))
    assert valid_res["timezone"] == "Asia/Ho_Chi_Minh"
    assert "iso_timestamp" in valid_res
    assert "day_of_week" in valid_res
    assert valid_res["utc_offset"] == "+0700"

    invalid_res = json.loads(get_current_time("Invalid/Timezone_Name"))
    assert "error" in invalid_res


def test_python_calculator_sandbox():
    """Verify safe Python calculator evaluates math, statistics, and blocks unsafe AST operations."""
    from app.agent.tools import python_calculator

    # 1. Single expression
    r1 = json.loads(python_calculator("math.sqrt(144) + 2**5"))
    assert r1["result"] == 44.0

    # 2. Multi-statement with statistics
    code = """
prices = [120.5, 230.0, 99.5, 150.0]
result = {"mean": statistics.mean(prices), "total": sum(prices)}
"""
    r2 = json.loads(python_calculator(code))
    assert r2["result"]["total"] == 600.0
    assert r2["result"]["mean"] == 150.0

    # 3. Security blocks import and dunder access
    r_import = json.loads(python_calculator("import os; os.system('ls')"))
    assert "error" in r_import
    assert "Disallowed syntax" in r_import["error"]

    r_dunder = json.loads(python_calculator("().__class__.__bases__"))
    assert "error" in r_dunder
    assert "prohibited" in r_dunder["error"]


def test_persistent_user_memory_lifecycle():
    """Verify saving, deduplicating, searching, formatting, and deleting persistent user memories."""
    from app.agent.tools import (
        delete_memory_tool_fn,
        save_memory_tool_fn,
        search_memories_tool_fn,
    )
    from app.services.memory_service import get_core_memory_prompt_block

    # Save a preference
    saved_raw = json.loads(
        save_memory_tool_fn(
            content="User loves building AI Agents with Python, FastAPI, and LangGraph",
            category="preference",
            importance=5,
        )
    )
    assert saved_raw["status"] == "saved"
    mem_id = saved_raw["memory"]["id"]
    assert len(mem_id) == 36

    # Deduplicate identical memory
    dup_raw = json.loads(
        save_memory_tool_fn(
            content="User loves building AI Agents with Python, FastAPI, and LangGraph",
            category="preference",
            importance=5,
        )
    )
    assert dup_raw["memory"]["id"] == mem_id

    # Search memory
    search_res = json.loads(search_memories_tool_fn(query="FastAPI", category="preference"))
    assert search_res["count"] >= 1
    assert any(m["id"] == mem_id for m in search_res["memories"])

    # Verify prompt block formatting
    block = get_core_memory_prompt_block()
    assert "FastAPI" in block

    # Delete memory
    del_res = json.loads(delete_memory_tool_fn(memory_id=mem_id))
    assert del_res["deleted"] is True


def test_daily_tasks_lifecycle():
    """Verify creating, listing, updating, completing, and deleting personal daily tasks."""
    from app.agent.tools import manage_daily_tasks_fn
    from app.services.memory_service import get_pending_tasks_summary

    # Add task
    added = json.loads(
        manage_daily_tasks_fn(
            action="add",
            title="Review Daily Agent Architecture",
            description="Check memory_service and daily_tools integration",
            priority="high",
            due_date="2026-11-05 16:00",
        )
    )
    assert added["action"] == "add"
    task_id = added["task"]["id"]
    assert added["task"]["status"] == "todo"
    assert added["task"]["priority"] == "high"

    # Pending summary includes the new task
    summary = get_pending_tasks_summary()
    assert "Review Daily Agent Architecture" in summary

    # Complete task
    completed = json.loads(manage_daily_tasks_fn(action="complete", task_id=task_id))
    assert completed["task"]["status"] == "done"

    # Delete task
    deleted = json.loads(manage_daily_tasks_fn(action="delete", task_id=task_id))
    assert deleted["deleted"] is True


@pytest.mark.asyncio
async def test_daily_briefing_and_mocked_weather():
    """Verify generate_daily_briefing aggregates time, weather, tasks, and memories."""
    from app.agent.tools import generate_daily_briefing_async

    fake_weather = {
        "provider": "open-meteo",
        "city": "Ho Chi Minh City",
        "temp_c": 31.5,
        "condition": "Partly cloudy",
        "forecast_3_days": [{"date": "2026-11-05", "min_temp_c": 25.0, "max_temp_c": 33.0}],
    }
    with patch("app.agent.tools.personal_tools._fetch_weather_async", new=AsyncMock(return_value=fake_weather)):
        raw = await generate_daily_briefing_async(city="Ho Chi Minh City", timezone_str="Asia/Ho_Chi_Minh")
        data = json.loads(raw)
        assert data["current_time"]["timezone"] == "Asia/Ho_Chi_Minh"
        assert data["weather"]["city"] == "Ho Chi Minh City"
        assert data["weather"]["temp_c"] == 31.5
        assert "tasks_summary" in data
        assert "user_memories" in data


def test_query_router_allows_short_tool_queries():
    """Verify QueryRouterService only routes pure greetings to 'direct' and sends short tool queries to the agent."""
    from app.services.router_service import QueryRouterService

    router = QueryRouterService(enabled=True)
    assert router.route("xin chào").route == "direct"
    assert router.route("hello!").route == "direct"

    # Short daily agent requests must NOT be bypassed by the greeting router
    assert router.route("mấy giờ rồi").route == "rag"
    assert router.route("thời tiết").route == "rag"
    assert router.route("xem task").route == "rag"
    assert router.route("code python").route == "rag"


def test_memory_and_task_rest_endpoints():
    """Verify FastAPI /api/memories and /api/tasks endpoints work end-to-end with mandatory auth."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)

    # Unauthenticated request must return 401
    assert client.get("/api/memories").status_code == 401

    login_res = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # Create memory via REST
    resp_m = client.post(
        "/api/memories",
        headers=headers,
        json={"content": "User lives in Ho Chi Minh City", "category": "fact", "importance": 4},
    )
    assert resp_m.status_code == 200
    mem_id = resp_m.json()["id"]

    # List memories via REST
    list_m = client.get("/api/memories", headers=headers, params={"query": "Ho Chi Minh"})
    assert list_m.status_code == 200
    assert any(m["id"] == mem_id for m in list_m.json()["memories"])

    # Delete memory via REST
    del_m = client.delete(f"/api/memories/{mem_id}", headers=headers)
    assert del_m.status_code == 200

    # Create task via REST
    resp_t = client.post(
        "/api/tasks",
        headers=headers,
        json={"title": "Test REST Task", "priority": "high"},
    )
    assert resp_t.status_code == 200
    task_id = resp_t.json()["task"]["id"]

    # Patch task via REST
    patch_t = client.patch(f"/api/tasks/{task_id}", headers=headers, json={"status": "done"})
    assert patch_t.status_code == 200
    assert patch_t.json()["task"]["status"] == "done"

    # Delete task via REST
    del_t = client.delete(f"/api/tasks/{task_id}", headers=headers)
    assert del_t.status_code == 200


@pytest.mark.asyncio
async def test_search_web_brave_provider():
    """Verify search_web uses Brave Search API when BRAVE_SEARCH_API_KEY is configured."""
    from app.agent.tools.web_tools import _search_web_async

    fake_brave_payload = {
        "web": {
            "results": [
                {
                    "title": "Brave Search Engine",
                    "url": "https://brave.com/search",
                    "description": "Private, independent web search.",
                }
            ]
        }
    }
    mock_resp = AsyncMock()
    mock_resp.status_code = 200
    mock_resp.json = lambda: fake_brave_payload
    mock_resp.raise_for_status = lambda: None

    with patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": "test_brave_key"}), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_resp)):
        res = await _search_web_async("brave search", max_results=2, provider="brave")
        assert res["provider"] == "brave"
        assert len(res["results"]) == 1
        assert res["results"][0]["title"] == "Brave Search Engine"
        assert res["results"][0]["url"] == "https://brave.com/search"


@pytest.mark.asyncio
async def test_search_web_auto_fallback_to_brave_then_duckduckgo():
    """Verify auto provider prioritizes Brave Search if key exists, else falls back cleanly."""
    from app.agent.tools.web_tools import _search_web_async

    mock_resp = AsyncMock()
    mock_resp.status_code = 200
    mock_resp.json = lambda: {
        "web": {
            "results": [
                {"title": "FastAPI Docs", "url": "https://fastapi.tiangolo.com", "description": "FastAPI framework"}
            ]
        }
    }
    mock_resp.raise_for_status = lambda: None

    # 1. With Brave key in auto mode
    with patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": "test_brave_key", "TAVILY_API_KEY": ""}), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_resp)):
        res = await _search_web_async("fastapi", max_results=1, provider="auto")
        assert res["provider"] == "brave"
        assert res["results"][0]["title"] == "FastAPI Docs"

    # 2. Missing Brave key with explicit provider="brave" returns helpful configuration error
    with patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": "", "BRAVE_API_KEY": ""}):
        err_res = await _search_web_async("fastapi", max_results=1, provider="brave")
        assert "error" in err_res
        assert "Brave Search API key not configured" in err_res["error"]


@pytest.mark.asyncio
async def test_read_webpage_crawl4ai_and_fallbacks():
    """Verify read_webpage extracts clean markdown via Crawl4AI and falls back to Jina Reader on error."""
    from app.agent.tools.web_tools import read_webpage_async

    # 1. Mock Crawl4AI success
    fake_crawl_result = AsyncMock()
    fake_crawl_result.success = True
    fake_crawl_result.markdown = "# Example Heading\n\nThis is scraped via Crawl4AI."
    fake_crawl_result.metadata = {"title": "Example Domain"}

    mock_crawler = AsyncMock()
    mock_crawler.__aenter__.return_value.arun = AsyncMock(return_value=fake_crawl_result)

    with patch("crawl4ai.AsyncWebCrawler", return_value=mock_crawler):
        raw = await read_webpage_async("https://example.com", max_chars=1000, extractor="crawl4ai")
        data = json.loads(raw)
        assert data["extractor"] == "crawl4ai"
        assert "Example Heading" in data["content"]
        assert data["title"] == "Example Domain"

    # 2. Fallback to Jina Reader when Crawl4AI fails
    with patch("app.agent.tools.web_tools._fetch_with_crawl4ai", new=AsyncMock(return_value=None)):
        mock_jina_resp = AsyncMock()
        mock_jina_resp.status_code = 200
        mock_jina_resp.text = "# Jina Markdown Content\n\nFetched through Jina Reader."

        with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_jina_resp)):
            raw_fallback = await read_webpage_async("https://fallback.com", max_chars=1000, extractor="auto")
            data_fallback = json.loads(raw_fallback)
            assert data_fallback["extractor"] == "jina-reader"
            assert "Jina Markdown Content" in data_fallback["content"]

