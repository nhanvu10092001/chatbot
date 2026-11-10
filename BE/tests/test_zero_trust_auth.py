"""Comprehensive TDD test suite for Zero-Trust Authentication, Refresh Rotation, and Multi-Tenant Isolation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as tc:
        yield tc


def test_argon2id_and_jwt_primitives() -> None:
    from app.auth.security import (
        create_access_token,
        decode_access_token,
        generate_refresh_token,
        hash_password,
        hash_token_sha256,
        validate_password_strength,
        verify_password,
    )

    # Password policy
    assert validate_password_strength("short1") is not None
    assert validate_password_strength("alllettersonly") is not None
    assert validate_password_strength("1234567890") is not None
    assert validate_password_strength("StrongPass2026!") is None

    # Argon2id hashing
    pw_hash = hash_password("StrongPass2026!")
    assert pw_hash.startswith("$argon2id$")
    ok, _ = verify_password("StrongPass2026!", pw_hash)
    assert ok is True
    bad_ok, _ = verify_password("WrongPass123", pw_hash)
    assert bad_ok is False

    # JWT access token
    token, ttl = create_access_token(
        {
            "id": "019a5000-0000-7000-8000-000000000001",
            "username": "alice",
            "email": "alice@example.com",
            "role": "user",
        },
        session_id="sess-123",
    )
    assert ttl == 900
    payload = decode_access_token(token)
    assert payload["sub"] == "019a5000-0000-7000-8000-000000000001"
    assert payload["username"] == "alice"
    assert payload["role"] == "user"
    assert payload["sid"] == "sess-123"

    # Refresh token
    raw_rt, rt_hash = generate_refresh_token()
    assert len(raw_rt) >= 48
    assert rt_hash == hash_token_sha256(raw_rt)


def test_unauthenticated_requests_are_rejected(client: TestClient) -> None:
    """Every protected endpoint must return 401 when called without credentials."""
    for path in [
        "/api/auth/me",
        "/api/files",
        "/api/memories",
        "/api/tasks",
        "/api/projects",
        "/api/skills",
        "/api/capabilities",
        "/api/chat/threads",
        "/api/admin/overview",
        "/api/admin/users",
    ]:
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 for unauthenticated GET {path}, got {res.status_code}"


def test_self_registration_login_and_refresh_token_rotation(client: TestClient) -> None:
    """Test user self-registration, HttpOnly cookie refresh rotation, and token reuse detection."""
    import uuid
    suffix = uuid.uuid4().hex[:6]
    email = f"user_{suffix}@example.com"
    username = f"user_{suffix}"

    # 1. Self-Register
    reg_res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "username": username,
            "full_name": "Test User",
            "password": "SecurePassword2026",
        },
    )
    assert reg_res.status_code == 200, reg_res.text
    reg_data = reg_res.json()
    assert reg_data["valid"] is True
    assert reg_data["username"] == username
    assert reg_data["email"] == email
    assert reg_data["role"] == "user"
    assert reg_data.get("access_token")
    first_refresh_cookie = reg_res.cookies.get("claude_refresh_token")
    assert first_refresh_cookie

    access_token = reg_data["access_token"]
    auth_headers = {"Authorization": f"Bearer {access_token}"}

    # 2. Verify /api/auth/me with Bearer JWT
    me_res = client.get("/api/auth/me", headers=auth_headers)
    assert me_res.status_code == 200
    assert me_res.json()["id"] == reg_data["id"]

    # 3. Rotate Refresh Token via /api/auth/refresh
    client.cookies.set("claude_refresh_token", first_refresh_cookie)
    refresh_res = client.post("/api/auth/refresh")
    assert refresh_res.status_code == 200, refresh_res.text
    second_refresh_cookie = refresh_res.cookies.get("claude_refresh_token")
    assert second_refresh_cookie
    assert second_refresh_cookie != first_refresh_cookie

    # 4. Reuse Detection: re-sending the OLD refresh token must fail AND revoke the entire token family!
    client.cookies.clear()
    client.cookies.set("claude_refresh_token", first_refresh_cookie)
    reuse_res = client.post("/api/auth/refresh")
    assert reuse_res.status_code == 401

    # Now even the second_refresh_cookie in the same family must be revoked!
    client.cookies.clear()
    client.cookies.set("claude_refresh_token", second_refresh_cookie)
    after_compromise_res = client.post("/api/auth/refresh")
    assert after_compromise_res.status_code == 401


def test_brute_force_account_lockout(client: TestClient) -> None:
    """5 consecutive wrong password attempts must lock the account for 15 minutes."""
    import uuid
    suffix = uuid.uuid4().hex[:6]
    username = f"locktest_{suffix}"
    email = f"locktest_{suffix}@example.com"

    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "username": username,
            "full_name": "Lockout Target",
            "password": "CorrectPassword123",
        },
    )
    assert reg.status_code == 200

    for idx in range(5):
        bad = client.post(
            "/api/auth/login",
            json={"username": username, "password": "WrongPassword999"},
        )
        if idx < 4:
            assert bad.status_code == 401
        else:
            assert bad.status_code == 423

    # 6th attempt even with the CORRECT password must be rejected with 423 Locked
    locked = client.post(
        "/api/auth/login",
        json={"username": username, "password": "CorrectPassword123"},
    )
    assert locked.status_code == 423
    assert "khóa" in locked.json()["detail"].lower()

    # Admin can unlock the account via PATCH /api/admin/users/{user_id}
    admin_login = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin123"},
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}

    unlock_res = client.patch(
        f"/api/admin/users/{reg.json()['id']}",
        headers=admin_headers,
        json={"unlock_account": True},
    )
    assert unlock_res.status_code == 200

    # Now login with the correct password succeeds!
    unlocked_login = client.post(
        "/api/auth/login",
        json={"username": username, "password": "CorrectPassword123"},
    )
    assert unlocked_login.status_code == 200
    assert unlocked_login.json()["valid"] is True


def test_multi_tenant_user_isolation(client: TestClient) -> None:
    """User A and User B must have completely isolated Memories, Tasks, Projects, and Chat Threads."""
    import uuid
    s1 = uuid.uuid4().hex[:6]
    s2 = uuid.uuid4().hex[:6]

    u1 = client.post(
        "/api/auth/register",
        json={
            "email": f"alice_{s1}@example.com",
            "username": f"alice_{s1}",
            "full_name": "Alice",
            "password": "AlicePassword123",
        },
    ).json()
    u2 = client.post(
        "/api/auth/register",
        json={
            "email": f"bob_{s2}@example.com",
            "username": f"bob_{s2}",
            "full_name": "Bob",
            "password": "BobPassword123",
        },
    ).json()

    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}

    # Alice creates a Memory, Task, Project, and Chat Thread
    m1 = client.post(
        "/api/memories",
        headers=h1,
        json={"content": "Alice secret project code 7788", "category": "project", "importance": 5},
    )
    assert m1.status_code == 200
    mem_id = m1.json()["id"]

    t1 = client.post(
        "/api/tasks",
        headers=h1,
        json={"title": "Alice private daily task", "priority": "high"},
    )
    assert t1.status_code == 200
    task_id = t1.json()["task"]["id"]

    p1 = client.post(
        "/api/projects",
        headers=h1,
        json={"name": "Alice Private Workspace", "instructions": "Alice only"},
    )
    assert p1.status_code == 200
    proj_id = p1.json()["id"]

    th1 = client.put(
        f"/api/chat/threads/thread-{s1}",
        headers=h1,
        json={
            "title": "Alice Private Chat",
            "messages": [{"id": "m1", "role": "user", "content": "Hello from Alice", "timestamp": 1000}],
        },
    )
    assert th1.status_code == 200

    # Bob queries Memories, Tasks, Projects, and Chat Threads -> MUST NOT see any of Alice's items!
    bob_memories = client.get("/api/memories", headers=h2).json()["memories"]
    assert all(m["id"] != mem_id for m in bob_memories)

    bob_tasks = client.get("/api/tasks", headers=h2).json()["tasks"]
    assert all(t["id"] != task_id for t in bob_tasks)

    bob_projects = client.get("/api/projects", headers=h2).json()["projects"]
    assert all(p["id"] != proj_id for p in bob_projects)

    bob_threads = client.get("/api/chat/threads", headers=h2).json()["threads"]
    assert all(th["id"] != f"thread-{s1}" for th in bob_threads)

    # Bob attempting to delete Alice's memory, task, or project must fail with 404
    assert client.delete(f"/api/memories/{mem_id}", headers=h2).status_code == 404
    assert client.delete(f"/api/tasks/{task_id}", headers=h2).status_code == 404
    assert client.delete(f"/api/projects/{proj_id}", headers=h2).status_code == 404

    # Bob cannot access /api/admin/users (403 Forbidden)
    assert client.get("/api/admin/users", headers=h2).status_code == 403


def test_browser_session_rejected_when_refresh_cookie_missing_or_expired(client: TestClient) -> None:
    """When X-Browser-Session: 1 is sent by the FE, deleting/expiring claude_refresh_token must return 401 even if Bearer JWT is still in RAM."""
    import uuid
    suffix = uuid.uuid4().hex[:6]
    reg = client.post(
        "/api/auth/register",
        json={
            "email": f"cookieexp_{suffix}@example.com",
            "username": f"cookieexp_{suffix}",
            "full_name": "Cookie Expiry User",
            "password": "CookiePass2026!",
        },
    )
    assert reg.status_code == 200
    access_token = reg.json()["access_token"]
    browser_headers = {
        "Authorization": f"Bearer {access_token}",
        "X-Browser-Session": "1",
    }

    # With active cookie present, browser request succeeds
    ok_res = client.get("/api/auth/me", headers=browser_headers)
    assert ok_res.status_code == 200

    # Simulate cookie expiration / deletion in the browser
    client.cookies.clear()

    # Even though Bearer JWT is still in RAM (not yet 15m old), browser request must fail with 401
    expired_res = client.get("/api/auth/me", headers=browser_headers)
    assert expired_res.status_code == 401
    files_res = client.get("/api/files", headers=browser_headers)
    assert files_res.status_code == 401


def test_forgot_reset_password_profile_update_and_personal_api_keys(client: TestClient) -> None:
    """Test Forgot/Reset Password (with account unlock & session revocation), Profile Update, and Personal API Keys."""
    import uuid
    suffix = uuid.uuid4().hex[:6]
    username = f"acct_{suffix}"
    email = f"acct_{suffix}@example.com"

    # 1. Register user
    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "username": username,
            "full_name": "Initial Name",
            "password": "InitialPassword123",
            "remember_me": False,
        },
    )
    assert reg.status_code == 200
    token1 = reg.json()["access_token"]
    headers1 = {"Authorization": f"Bearer {token1}"}

    # 2. Update profile (full_name & default_model)
    target_model = "claude-sonnet-4-6"
    prof = client.patch(
        "/api/auth/profile",
        headers=headers1,
        json={"full_name": "Updated Full Name", "default_model": target_model},
    )
    assert prof.status_code == 200
    assert prof.json()["full_name"] == "Updated Full Name"
    assert prof.json()["default_model"] == target_model

    # 3. Non-admin is strictly forbidden from creating personal API keys (single-admin model)
    create_key_res = client.post(
        "/api/auth/api-keys",
        headers=headers1,
        json={"name": "My CLI Key"},
    )
    assert create_key_res.status_code == 403

    # Admin is authorized to create, list, use, and delete API keys
    from app.services.auth_service import DEFAULT_SEED_KEYS
    admin_headers = {"X-API-Key": DEFAULT_SEED_KEYS[0]["key_value"]}
    admin_key_res = client.post(
        "/api/auth/api-keys",
        headers=admin_headers,
        json={"name": "Admin Key for CLI"},
    )
    assert admin_key_res.status_code == 200
    personal_key_val = admin_key_res.json()["key_value"]
    personal_key_id = admin_key_res.json()["id"]
    assert personal_key_val.startswith("sk-claude-user-") or personal_key_val.startswith("sk-claude-")

    list_keys_res = client.get("/api/auth/api-keys", headers=admin_headers)
    assert list_keys_res.status_code == 200
    assert any(k["id"] == personal_key_id for k in list_keys_res.json()["keys"])

    # Authenticate using the newly created API key
    key_me_res = client.get("/api/auth/me", headers={"X-API-Key": personal_key_val})
    assert key_me_res.status_code == 200

    # Delete the API key
    del_key_res = client.delete(f"/api/auth/api-keys/{personal_key_id}", headers=admin_headers)
    assert del_key_res.status_code == 200
    assert client.get("/api/auth/me", headers={"X-API-Key": personal_key_val}).status_code == 401

    # 4. Forgot password & Reset password (revokes old sessions and sets new password)
    forgot_res = client.post("/api/auth/forgot-password", json={"identifier": email})
    assert forgot_res.status_code == 200
    otp_code = forgot_res.json()["dev_reset_code"]
    assert len(otp_code) == 6

    reset_res = client.post(
        "/api/auth/reset-password",
        json={
            "identifier": email,
            "reset_code": otp_code,
            "new_password": "ResetPassword2026!",
        },
    )
    assert reset_res.status_code == 200

    # Old session token1 must now be revoked!
    assert client.get("/api/auth/me", headers=headers1).status_code == 401

    # Login with new password succeeds!
    new_login = client.post(
        "/api/auth/login",
        json={"username": username, "password": "ResetPassword2026!"},
    )
    assert new_login.status_code == 200


