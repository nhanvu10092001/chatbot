"""Comprehensive test suite for Claude Web & Enterprise Admin Console features."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agent.tools import TOOLS_CATALOG, get_agent_tools
from app.main import app
from app.prompts import get_skill_prompt_by_id_or_slug, load_builtin_skills
from app.services.auth_service import (
    DEFAULT_SEED_KEYS,
    ensure_seed_data_sync,
)
from app.services.chat_stream_service import ThinkingTagSplitter as _ThinkingTagSplitter

DEFAULT_ADMIN_KEY = DEFAULT_SEED_KEYS[0]["key_value"]
DEFAULT_PRO_USER_KEY = DEFAULT_SEED_KEYS[1]["key_value"]
DEFAULT_FAST_USER_KEY = DEFAULT_SEED_KEYS[2]["key_value"]


@pytest.fixture(scope="module")
def client() -> TestClient:
    ensure_seed_data_sync()
    with TestClient(app) as tc:
        yield tc


def test_demo_keys_and_login_entitlements(client: TestClient) -> None:
    # Login with Master Admin Key -> full access + JWT access_token
    admin_res = client.post("/api/auth/login", json={"api_key": DEFAULT_ADMIN_KEY})
    assert admin_res.status_code == 200
    admin_data = admin_res.json()
    assert admin_data["role"] == "admin"
    assert admin_data.get("access_token")
    assert len(admin_data["models"]) >= 3

    # Login with Fast User Key -> restricted to Haiku / Flash models
    fast_res = client.post("/api/auth/login", json={"api_key": DEFAULT_FAST_USER_KEY})
    assert fast_res.status_code == 200
    fast_data = fast_res.json()
    assert fast_data["role"] == "user"
    fast_model_ids = [m["id"] for m in fast_data["models"]]
    assert len(fast_model_ids) >= 1
    assert len(fast_model_ids) <= len(admin_data["models"])

    # Invalid API Key -> 401
    bad_res = client.post("/api/auth/login", json={"api_key": "sk-invalid-key-000"})
    assert bad_res.status_code == 401


def test_admin_api_key_crud_and_model_assignment(client: TestClient) -> None:
    headers = {"X-API-Key": DEFAULT_ADMIN_KEY}

    # Overview
    ov = client.get("/api/admin/overview", headers=headers)
    assert ov.status_code == 200
    assert "total_models" in ov.json()

    # Create a custom API key restricted to 2 specific models
    models_res = client.get("/api/admin/models", headers=headers)
    assert models_res.status_code == 200
    all_models = models_res.json()["models"]
    chosen_ids = [m["id"] for m in all_models[:2]]

    create_res = client.post(
        "/api/admin/api-keys",
        headers=headers,
        json={
            "name": "QA Team Restricted Key",
            "role": "user",
            "allowed_models": chosen_ids,
            "default_model": chosen_ids[0],
            "rate_limit_rpm": 30,
        },
    )
    assert create_res.status_code == 200
    created_key = create_res.json()
    key_id = created_key["id"]
    key_val = created_key["key_value"]

    # Login with the newly created key and verify only those 2 models are returned
    login_res = client.post("/api/auth/login", json={"api_key": key_val})
    assert login_res.status_code == 200
    returned_ids = [m["id"] for m in login_res.json()["models"]]
    assert set(returned_ids) == set(chosen_ids)

    # Delete the test key
    del_res = client.delete(f"/api/admin/api-keys/{key_id}", headers=headers)
    assert del_res.status_code == 200


def test_capabilities_skills_and_projects_crud(client: TestClient) -> None:
    headers = {"X-API-Key": DEFAULT_PRO_USER_KEY}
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


def test_admin_settings_api_key_configuration(client: TestClient) -> None:
    headers = {"X-API-Key": DEFAULT_ADMIN_KEY}

    # 1. GET /api/admin/settings
    res = client.get("/api/admin/settings", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert "upstream_url" in data
    assert "provider" in data
    assert "has_api_key" in data

    # 2. PUT /api/admin/settings with API key
    put_res = client.put(
        "/api/admin/settings",
        headers=headers,
        json={
            "upstream_url": "http://localhost:8080",
            "provider": "openai",
            "api_key": "sk-test-super-secret-key-123456",
            "temperature": 0.5,
        },
    )
    assert put_res.status_code == 200
    updated = put_res.json()
    assert updated["has_api_key"] is True
    assert updated["provider"] == "openai"
    assert updated["temperature"] == 0.5
    assert "••••" in updated["api_key_masked"]
    assert "123456" not in updated["api_key_masked"]

    # 3. PUT /api/admin/settings with clear_api_key
    clear_res = client.put(
        "/api/admin/settings",
        headers=headers,
        json={"clear_api_key": True},
    )
    assert clear_res.status_code == 200
    cleared = clear_res.json()
    assert cleared["has_api_key"] is False
    assert cleared["api_key_masked"] == ""
