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
    engine = create_engine("sqlite:///:memory:")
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
    assert "google-mail" in auth_url.lower()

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
