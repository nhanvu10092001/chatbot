"""Tests verifying removal of ClientAPIKey authentication and personal API keys endpoints."""

import importlib.util
import os
from pathlib import Path
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-test-secret-key-test-secret-key-test")

# Load auth_router directly to avoid uncleaned admin_router imports from Task 3
spec = importlib.util.spec_from_file_location(
    "auth_router_module",
    Path(__file__).parent.parent / "app" / "routers" / "auth_router.py",
)
auth_router_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auth_router_module)
auth_router = auth_router_module.router

app = FastAPI()
app.include_router(auth_router)


@pytest.fixture()
def client():
    with TestClient(app) as tc:
        yield tc


def test_x_api_key_no_longer_authenticates(client: TestClient):
    """GET /api/auth/me with X-API-Key header returns 401."""
    res = client.get("/api/auth/me", headers={"X-API-Key": "sk-claude-admin-master-2026"})
    assert res.status_code == 401


def test_api_keys_endpoint_removed(client: TestClient):
    """GET /api/auth/api-keys returns 404 or 405."""
    res = client.get("/api/auth/api-keys")
    assert res.status_code in (404, 405)


def test_login_and_jwt_bearer_auth(client: TestClient):
    """POST /api/auth/login with email/password works and returns valid JWT access token.
    GET /api/auth/me with Authorization: Bearer <token> succeeds.
    """
    login_res = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "admin123"},
    )
    assert login_res.status_code == 200
    data = login_res.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "api_key" not in data

    token = data["access_token"]
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["username"] == "admin"
    assert me_data["role"] == "admin"
