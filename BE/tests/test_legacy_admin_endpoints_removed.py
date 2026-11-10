"""Tests verifying removal of legacy admin endpoints (/api/admin/api-keys, /api/admin/models, /api/admin/settings)."""

import os
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-test-secret-key-test-secret-key-test")

from app.main import app


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def admin_headers(client: TestClient) -> dict[str, str]:
    login_res = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "admin123"},
    )
    assert login_res.status_code == 200, f"Admin login failed: {login_res.text}"
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_legacy_admin_api_keys_endpoints_removed(client: TestClient, admin_headers: dict[str, str]) -> None:
    """Verify all /api/admin/api-keys endpoints return 404."""
    assert client.get("/api/admin/api-keys", headers=admin_headers).status_code == 404
    assert client.post("/api/admin/api-keys", headers=admin_headers, json={"name": "test"}).status_code == 404
    assert client.patch("/api/admin/api-keys/key-123", headers=admin_headers, json={"name": "test"}).status_code == 404
    assert client.delete("/api/admin/api-keys/key-123", headers=admin_headers).status_code == 404


def test_legacy_admin_models_endpoints_removed(client: TestClient, admin_headers: dict[str, str]) -> None:
    """Verify all /api/admin/models endpoints return 404."""
    assert client.get("/api/admin/models", headers=admin_headers).status_code == 404
    assert client.post("/api/admin/models/sync", headers=admin_headers).status_code == 404
    assert client.patch("/api/admin/models/claude-sonnet", headers=admin_headers, json={"display_name": "New"}).status_code == 404


def test_legacy_admin_settings_endpoints_removed(client: TestClient, admin_headers: dict[str, str]) -> None:
    """Verify all /api/admin/settings endpoints return 404."""
    assert client.get("/api/admin/settings", headers=admin_headers).status_code == 404
    assert client.put("/api/admin/settings", headers=admin_headers, json={"upstream_url": "http://localhost"}).status_code == 404
    assert client.post("/api/admin/settings/test", headers=admin_headers, json={}).status_code == 404


def test_admin_overview_returns_updated_metrics_without_legacy_models_or_keys(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    """Verify GET /api/admin/overview returns user, storage, tool, and skill metrics without legacy models/keys."""
    res = client.get("/api/admin/overview", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    # Required stats
    assert "total_users" in data
    assert "active_users" in data
    assert "locked_users" in data
    assert "total_files" in data
    assert "storage_size_bytes" in data
    assert "total_tools" in data
    assert "total_skills" in data

    # Legacy fields removed
    assert "total_keys" not in data
    assert "active_keys" not in data
    assert "total_models" not in data
    assert "enabled_models" not in data
    assert "upstream_url" not in data
