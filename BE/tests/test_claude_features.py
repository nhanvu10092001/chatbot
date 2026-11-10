"""Comprehensive test suite for Claude Web & Enterprise Admin Console features."""

from __future__ import annotations

import os

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-test-secret-key-test-secret-key-test")

import pytest
from fastapi.testclient import TestClient

from app.agent.tools import TOOLS_CATALOG, get_agent_tools
from app.main import app
from app.prompts import get_skill_prompt_by_id_or_slug, load_builtin_skills
from app.services.auth_service import ensure_seed_data_sync
from app.services.chat_stream_service import ThinkingTagSplitter as _ThinkingTagSplitter


@pytest.fixture(scope="module")
def client() -> TestClient:
    ensure_seed_data_sync()
    with TestClient(app) as tc:
        yield tc


def get_auth_token(client: TestClient, identifier: str = "admin", password: str = "admin123") -> str:
    res = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert res.status_code == 200, f"Login failed for {identifier}: {res.text}"
    return res.json()["access_token"]


def test_seed_users_login(client: TestClient) -> None:
    # 1. Login with Admin credentials
    admin_token = get_auth_token(client, "admin", "admin123")
    assert admin_token
    admin_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
    assert admin_me.status_code == 200
    assert admin_me.json()["role"] == "admin"

    # 2. Login with Pro User credentials
    pro_token = get_auth_token(client, "pro_user", "ProUser2026!")
    assert pro_token
    pro_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {pro_token}"})
    assert pro_me.status_code == 200
    assert pro_me.json()["role"] == "user"

    # 3. Login with Fast User credentials
    fast_token = get_auth_token(client, "fast_user", "FastUser2026!")
    assert fast_token
    fast_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {fast_token}"})
    assert fast_me.status_code == 200
    assert fast_me.json()["role"] == "user"

    # 4. Invalid credentials -> 401
    bad_res = client.post("/api/auth/login", json={"identifier": "nonexistent", "password": "wrong"})
    assert bad_res.status_code == 401


def test_capabilities_skills_and_projects_crud(client: TestClient) -> None:
    token = get_auth_token(client, "pro_user", "ProUser2026!")
    headers = {"Authorization": f"Bearer {token}"}

    cap_res = client.get("/api/capabilities", headers=headers)
    assert cap_res.status_code == 200
    cap = cap_res.json()
    assert len(cap["tools"]) == 18
    assert len(cap["skills"]) >= 6
    assert len(cap["styles"]) == 4

    # Create Custom Skill
    sk_res = client.post(
        "/api/skills",
        headers=headers,
        json={
            "name": "Pytest Specialist",
            "slug": "pytest-specialist",
            "description": "Writes clean unit tests",
            "icon": "Sparkles",
            "category": "Engineering",
            "system_prompt": "Always write concise pytest fixtures.",
        },
    )
    assert sk_res.status_code == 200
    sk_id = sk_res.json()["id"]

    # Delete Custom Skill
    del_sk = client.delete(f"/api/skills/{sk_id}", headers=headers)
    assert del_sk.status_code == 200

    # Create Project Workspace
    proj_res = client.post(
        "/api/projects",
        headers=headers,
        json={
            "name": "Claude Architecture Review",
            "description": "System design project",
            "icon": "FolderKanban",
            "color": "#C96442",
            "instructions": "Prefer diagrams and clean interfaces.",
            "file_ids": [],
        },
    )
    assert proj_res.status_code == 200
    proj_id = proj_res.json()["id"]

    # Update Project
    upd_proj = client.put(
        f"/api/projects/{proj_id}",
        headers=headers,
        json={"name": "Claude Architecture v2", "instructions": "Updated instructions"},
    )
    assert upd_proj.status_code == 200
    assert upd_proj.json()["name"] == "Claude Architecture v2"

    # Delete Project
    del_proj = client.delete(f"/api/projects/{proj_id}", headers=headers)
    assert del_proj.status_code == 200


def test_builtin_skills_and_dynamic_tool_filtering() -> None:
    skills = load_builtin_skills()
    assert len(skills) == 6
    skill_obj = get_skill_prompt_by_id_or_slug("deep-research")
    assert skill_obj is not None
    assert "Deep Research" in skill_obj["name"]

    all_tools = get_agent_tools(None)
    assert len(all_tools) == len(TOOLS_CATALOG) == 18

    subset = get_agent_tools(["search_web", "get_current_time"])
    assert len(subset) == 2
    assert {t.name for t in subset} == {"search_web", "get_current_time"}

    empty = get_agent_tools([])
    assert len(empty) == 0


def test_thinking_tag_splitter() -> None:
    splitter = _ThinkingTagSplitter()
    chunks = [
        splitter.feed("<think"),
        splitter.feed("ing>Step 1: analyze query"),
        splitter.feed(" and plan.</thinking>Final answer here!"),
        splitter.flush(),
    ]

    thinking_text = "".join(th for th, _ in chunks)
    visible_text = "".join(tx for _, tx in chunks)

    assert thinking_text == "Step 1: analyze query and plan."
    assert visible_text == "Final answer here!"


def test_turn_feature_directives_thinking_mode() -> None:
    from app.services.chat_stream_service import _build_turn_feature_directives

    dir_thinking = _build_turn_feature_directives({"thinking_mode": True})
    assert "<extended_thinking_mode>" in dir_thinking

    dir_no_thinking = _build_turn_feature_directives({"thinking_mode": False})
    assert "<no_thinking_mode>" in dir_no_thinking


def test_langchain_thinking_parameters() -> None:
    from llm_utils_llm import LLMFactory

    # 1. Gemini: thinking_budget=0 when thinking_mode=False; 2048 when True
    m_gemini_no = LLMFactory.create_llm({
        "provider": "google_genai",
        "model": "gemini-2.0-flash",
        "api_key": "dummy-key",
        "thinking_mode": False,
    })
    assert getattr(m_gemini_no, "thinking_budget", None) == 0

    m_gemini_yes = LLMFactory.create_llm({
        "provider": "google_genai",
        "model": "gemini-2.0-flash",
        "api_key": "dummy-key",
        "thinking_mode": True,
    })
    assert getattr(m_gemini_yes, "thinking_budget", None) == 2048

    # 2. Claude: thinking=None when thinking_mode=False; thinking enabled when True
    m_claude_no = LLMFactory.create_llm({
        "provider": "anthropic",
        "model": "claude-3-7-sonnet-20250219",
        "api_key": "dummy-key",
        "thinking_mode": False,
    })
    assert getattr(m_claude_no, "thinking", None) is None

    m_claude_yes = LLMFactory.create_llm({
        "provider": "anthropic",
        "model": "claude-3-7-sonnet-20250219",
        "api_key": "dummy-key",
        "thinking_mode": True,
    })
    claude_th = getattr(m_claude_yes, "thinking", None)
    assert isinstance(claude_th, dict) and claude_th.get("type") == "enabled"

    # 3. Ollama: reasoning=False when thinking_mode=False; True when True
    m_ollama_no = LLMFactory.create_llm({
        "provider": "ollama",
        "model": "deepseek-r1",
        "thinking_mode": False,
    })
    assert getattr(m_ollama_no, "reasoning", None) is False

    m_ollama_yes = LLMFactory.create_llm({
        "provider": "ollama",
        "model": "deepseek-r1",
        "thinking_mode": True,
    })
    assert getattr(m_ollama_yes, "reasoning", None) is True


def test_rbac_tools_and_skills_scoping(client: TestClient) -> None:
    admin_token = get_auth_token(client, "admin", "admin123")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Create a user with restricted tools (only search_web) and restricted skills (only deep-research)
    test_username = "scoped_user_qa"
    client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={
            "username": test_username,
            "email": "scoped_user_qa@claude.local",
            "password": "SecurePassword123!",
            "role": "user",
            "allowed_models": ["claude-sonnet-4-6"],
            "allowed_tools": ["search_web"],
            "allowed_skills": ["deep-research"],
        },
    )

    # 2. Login as this scoped user
    login_res = client.post(
        "/api/auth/login",
        json={"username": test_username, "password": "SecurePassword123!"},
    )
    assert login_res.status_code == 200
    user_token = login_res.json()["access_token"]
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # 3. Check /api/capabilities -> tools and skills must be strictly filtered
    cap_res = client.get("/api/capabilities", headers=user_headers)
    assert cap_res.status_code == 200
    cap_data = cap_res.json()

    tool_names = [t["name"] for t in cap_data["tools"]]
    assert tool_names == ["search_web"]
    assert "python_calculator" not in tool_names
    assert "execute_python" not in tool_names
    assert "search_documents" not in tool_names

    skill_slugs = [s["slug"] for s in cap_data["skills"]]
    assert "deep-research" in skill_slugs
    assert "code-architect" not in skill_slugs
