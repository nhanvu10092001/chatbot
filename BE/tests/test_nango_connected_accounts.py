"""Unit and Integration tests for Self-Hosted Nango & Multi-Tenant Connected Accounts.

Verifies:
- Service initialization and integration catalog discovery.
- User account connection initiation, verification, and revocation.
- Strict Zero-Leakage: User A credentials and personal tools are never accessible by User B.
"""

import uuid
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.account import UserConnectedAccount
from app.models.auth import User
from app.services.nango_service import (
    disconnect_user_account,
    get_user_personal_tools,
    initiate_user_connection,
    list_user_integrations,
    verify_and_activate_connection,
)


@pytest.fixture
def db_session():
    """Create an isolated in-memory SQLite database session for unit testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Create two test users
    user_a = User(
        id=f"user_a_{uuid.uuid4().hex[:8]}",
        email="usera@example.com",
        username="user_a",
        password_hash="test_hash_a",
        role="user",
    )
    user_b = User(
        id=f"user_b_{uuid.uuid4().hex[:8]}",
        email="userb@example.com",
        username="user_b",
        password_hash="test_hash_b",
        role="user",
    )
    session.add_all([user_a, user_b])
    session.commit()

    yield session

    session.close()
    Base.metadata.drop_all(bind=engine)


def test_list_user_integrations_defaults(db_session):
    """Test listing integrations when no accounts are connected."""
    user = db_session.query(User).filter_by(username="user_a").first()
    integrations = list_user_integrations(db=db_session, user_id=user.id)

    assert len(integrations) >= 5
    app_slugs = [app.app_name for app in integrations]
    assert "google-mail" in app_slugs
    assert "google-calendar" in app_slugs
    assert "microsoft-mail" in app_slugs

    for app in integrations:
        assert app.is_connected is False
        assert app.account_identifier is None


def test_initiate_and_activate_connection(db_session):
    """Test initiating and activating an account connection via Nango."""
    user = db_session.query(User).filter_by(username="user_a").first()

    # 1. Initiate connection
    auth_url, conn_id = initiate_user_connection(
        db=db_session,
        user_id=user.id,
        app_name="google-mail",
        callback_url="http://localhost:3000/callback",
    )
    assert auth_url is not None
    assert "session_token=" in auth_url.lower() or "google-mail" in auth_url.lower()
    assert "apiurl=" in auth_url.lower()

    # Verify pending state in DB
    record = (
        db_session.query(UserConnectedAccount)
        .filter_by(user_id=user.id, app_name="google-mail")
        .first()
    )
    assert record is not None
    assert record.status == "PENDING"

    # 2. Activate connection
    activated = verify_and_activate_connection(
        db=db_session,
        user_id=user.id,
        app_name="google-mail",
        connection_id=user.id,
        account_identifier="usera.work@gmail.com",
    )
    assert activated is True

    # 3. Check listing now reflects ACTIVE
    integrations = list_user_integrations(db=db_session, user_id=user.id)
    gmail_app = next(app for app in integrations if app.app_name == "google-mail")
    assert gmail_app.is_connected is True
    assert gmail_app.account_identifier == "usera.work@gmail.com"


def test_zero_leakage_multi_tenant_isolation(db_session):
    """Strict verification: User A's connected credentials and personal tools NEVER leak to User B."""
    user_a = db_session.query(User).filter_by(username="user_a").first()
    user_b = db_session.query(User).filter_by(username="user_b").first()

    # User A connects Gmail
    verify_and_activate_connection(
        db=db_session,
        user_id=user_a.id,
        app_name="google-mail",
        connection_id=user_a.id,
        account_identifier="usera@gmail.com",
    )

    # 1. Verify User A sees it connected
    user_a_apps = list_user_integrations(db=db_session, user_id=user_a.id)
    user_a_gmail = next(app for app in user_a_apps if app.app_name == "google-mail")
    assert user_a_gmail.is_connected is True
    assert user_a_gmail.account_identifier == "usera@gmail.com"

    # 2. Verify User B sees it as DISCONNECTED and EMPTY
    user_b_apps = list_user_integrations(db=db_session, user_id=user_b.id)
    user_b_gmail = next(app for app in user_b_apps if app.app_name == "google-mail")
    assert user_b_gmail.is_connected is False
    assert user_b_gmail.account_identifier is None

    # 3. User B cannot disconnect User A's account
    disconnected = disconnect_user_account(db=db_session, user_id=user_b.id, app_name="google-mail")
    assert disconnected is False

    # User A's account must still exist and be intact
    record_a = (
        db_session.query(UserConnectedAccount)
        .filter_by(user_id=user_a.id, app_name="google-mail")
        .first()
    )
    assert record_a is not None
    assert record_a.account_identifier == "usera@gmail.com"

    # 4. Loading tools for User A returns tools bound to User A
    tools_a = get_user_personal_tools(user_id=user_a.id, db=db_session)
    assert len(tools_a) > 0
    tool_names = [t.name for t in tools_a]
    assert "gmail_search_emails" in tool_names
    assert "gmail_send_email" in tool_names

    # Loading tools for User B yields empty list (no leakage of User A's tools)
    tools_b = get_user_personal_tools(user_id=user_b.id, db=db_session)
    assert len(tools_b) == 0

    # Calling with None user_id also yields empty list
    assert get_user_personal_tools(user_id=None, db=db_session) == []


def test_disconnect_user_account(db_session):
    """Test disconnecting an active account."""
    user = db_session.query(User).filter_by(username="user_a").first()

    # Activate
    verify_and_activate_connection(
        db=db_session,
        user_id=user.id,
        app_name="microsoft-mail",
        account_identifier="usera@outlook.com",
    )

    # Disconnect
    success = disconnect_user_account(db=db_session, user_id=user.id, app_name="microsoft-mail")
    assert success is True

    # Check listing is now disconnected
    integrations = list_user_integrations(db=db_session, user_id=user.id)
    outlook_app = next(app for app in integrations if app.app_name == "microsoft-mail")
    assert outlook_app.is_connected is False


# ---------------------------------------------------------------------------
# FastAPI REST API Endpoint Tests with current_user as Dict (regression test)
# ---------------------------------------------------------------------------

from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db
from app.auth.dependencies import get_current_user


def test_api_unauthorized_when_not_logged_in(db_session):
    """Verify that calling /api/accounts/integrations without auth headers returns 401."""
    # Ensure no dependency overrides
    app.dependency_overrides.clear()
    client = TestClient(app)
    res = client.get("/api/accounts/integrations")
    assert res.status_code == 401
    res_alias = client.get("/accounts/integrations")
    assert res_alias.status_code == 401


def test_api_endpoints_with_dict_current_user_and_isolation(db_session):
    """Full HTTP API regression test:
    
    1. current_user is passed as a Dict[str, Any] (exact format returned by get_current_user).
    2. GET /api/accounts/integrations returns 200 with supported apps.
    3. GET /accounts/integrations (alias) returns 200 with identical data.
    4. POST /api/accounts/google-mail/connect returns 200 with auth_url.
    5. POST /api/accounts/google-mail/verify activates the account.
    6. Multi-tenant isolation: User B checking integrations sees google-mail as NOT connected.
    7. User B attempting DELETE /api/accounts/google-mail returns 404 (cannot touch User A's account).
    8. User A disconnecting via DELETE /api/accounts/google-mail succeeds with 200.
    """
    user_a = db_session.query(User).filter_by(username="user_a").first()
    user_b = db_session.query(User).filter_by(username="user_b").first()

    # Active user context for dependency injection
    mock_user_context = {
        "id": user_a.id,
        "email": user_a.email,
        "username": user_a.username,
        "role": "user",
    }

    def override_get_db():
        yield db_session

    def override_get_current_user():
        return mock_user_context

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    client = TestClient(app)

    try:
        # 1. GET /api/accounts/integrations as User A
        res = client.get("/api/accounts/integrations")
        assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
        data = res.json()
        assert "apps" in data
        assert len(data["apps"]) >= 5
        gmail = next(a for a in data["apps"] if a["app_name"] == "google-mail")
        assert gmail["is_connected"] is False

        # 2. GET /accounts/integrations (alias path) as User A
        res_alias = client.get("/accounts/integrations")
        assert res_alias.status_code == 200, f"Alias expected 200, got {res_alias.status_code}: {res_alias.text}"
        assert len(res_alias.json()["apps"]) == len(data["apps"])

        # 3. POST /api/accounts/google-mail/connect as User A
        res_conn = client.post(
            "/api/accounts/google-mail/connect",
            json={"callback_url": "http://localhost:3000/callback"},
        )
        assert res_conn.status_code == 200, f"Connect expected 200, got {res_conn.status_code}: {res_conn.text}"
        conn_data = res_conn.json()
        assert "auth_url" in conn_data
        assert "session_token=" in conn_data["auth_url"].lower() or "google-mail" in conn_data["auth_url"].lower()
        assert conn_data["status"] == "INITIATED"

        # 4. POST /api/accounts/google-mail/verify as User A
        res_verify = client.post(
            "/api/accounts/google-mail/verify",
            json={"connection_id": user_a.id},
        )
        assert res_verify.status_code == 200, f"Verify expected 200, got {res_verify.status_code}: {res_verify.text}"
        assert res_verify.json()["success"] is True

        # Check that GET /api/accounts/integrations now shows connected
        res_after_verify = client.get("/api/accounts/integrations")
        assert res_after_verify.status_code == 200
        gmail_updated = next(a for a in res_after_verify.json()["apps"] if a["app_name"] == "google-mail")
        assert gmail_updated["is_connected"] is True

        # 5. Switch current_user to User B
        mock_user_context["id"] = user_b.id
        mock_user_context["email"] = user_b.email
        mock_user_context["username"] = user_b.username

        # User B queries integrations: MUST show google-mail is NOT connected
        res_user_b = client.get("/api/accounts/integrations")
        assert res_user_b.status_code == 200
        user_b_gmail = next(a for a in res_user_b.json()["apps"] if a["app_name"] == "google-mail")
        assert user_b_gmail["is_connected"] is False, "Zero-Leakage failure: User B sees User A's connected account!"

        # User B attempts to delete google-mail: MUST return 404
        res_del_b = client.delete("/api/accounts/google-mail")
        assert res_del_b.status_code == 404, "Security failure: User B was able to modify User A's connected account!"

        # 6. Switch back to User A and disconnect
        mock_user_context["id"] = user_a.id
        mock_user_context["email"] = user_a.email
        mock_user_context["username"] = user_a.username

        res_del_a = client.delete("/api/accounts/google-mail")
        assert res_del_a.status_code == 200
        assert res_del_a.json()["success"] is True

        # Confirm User A now sees it disconnected
        res_final = client.get("/api/accounts/integrations")
        gmail_final = next(a for a in res_final.json()["apps"] if a["app_name"] == "google-mail")
        assert gmail_final["is_connected"] is False

    finally:
        app.dependency_overrides.clear()


def test_api_real_jwt_bearer_authentication(db_session):
    """Test calling /api/accounts/integrations with a real signed JWT via Authorization: Bearer header.
    
    CRITICAL: Does NOT override get_current_user. The full authentication and user extraction pipeline
    executes against real JWT claims to ensure get_user_integrations handles the Dict return type properly.
    """
    from app.auth.security import create_access_token

    user = db_session.query(User).filter_by(username="user_a").first()
    token, _ = create_access_token(
        {"id": user.id, "username": user.username, "email": user.email, "role": "user"}
    )

    def override_get_db():
        yield db_session

    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = override_get_db

    client = TestClient(app)
    try:
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Standard /api/accounts/integrations with real JWT
        res = client.get("/api/accounts/integrations", headers=headers)
        assert res.status_code == 200, f"Expected 200 with real JWT, got {res.status_code}: {res.text}"
        data = res.json()
        assert "apps" in data
        assert len(data["apps"]) >= 5

        # 2. Alias /accounts/integrations with real JWT
        res_alias = client.get("/accounts/integrations", headers=headers)
        assert res_alias.status_code == 200, f"Expected 200 for alias with real JWT, got {res_alias.status_code}: {res_alias.text}"
        assert len(res_alias.json()["apps"]) == len(data["apps"])

        # 3. Connect endpoint with real JWT
        res_connect = client.post(
            "/api/accounts/google-mail/connect",
            headers=headers,
            json={"callback_url": "http://localhost:3000/callback"},
        )
        assert res_connect.status_code == 200, f"Expected 200 for connect, got {res_connect.status_code}: {res_connect.text}"
        assert "auth_url" in res_connect.json()
    finally:
        app.dependency_overrides.clear()


