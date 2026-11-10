"""FastAPI router for User Connected 3rd-Party Accounts & Nango Integrations."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.schemas.account import (
    ConnectAccountRequest,
    ConnectAccountResponse,
    DisconnectResponse,
    IntegrationListResponse,
    VerifyConnectionRequest,
)
from app.services.nango_service import (
    disconnect_user_account,
    initiate_user_connection,
    list_user_integrations,
    verify_and_activate_connection,
)

logger = logging.getLogger("BE.routers.connected_accounts")


def _extract_user_id(user: Any) -> str:
    """Robustly extract user_id whether current_user is a dict or a User model instance."""
    if isinstance(user, dict):
        uid = user.get("id") or user.get("user_id")
    else:
        uid = getattr(user, "id", None) or getattr(user, "user_id", None)
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User identity could not be resolved from authentication context.",
        )
    return str(uid)


_sub_router = APIRouter(tags=["Connected Accounts"])


@_sub_router.get("/integrations", response_model=IntegrationListResponse)
def get_user_integrations(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve all supported personalized apps and their connection status for the logged-in user."""
    user_id = _extract_user_id(current_user)
    apps = list_user_integrations(db=db, user_id=user_id)
    return IntegrationListResponse(apps=apps)


@_sub_router.post("/{app_name}/connect", response_model=ConnectAccountResponse)
def connect_account(
    app_name: str,
    payload: Optional[ConnectAccountRequest] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Initiate an OAuth connection for the specified app and current user."""
    user_id = _extract_user_id(current_user)
    callback_url = payload.callback_url if payload else None
    auth_url, connection_id = initiate_user_connection(
        db=db,
        user_id=user_id,
        app_name=app_name,
        callback_url=callback_url,
    )

    if not auth_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate authorization URL for app '{app_name}'",
        )

    return ConnectAccountResponse(
        auth_url=auth_url,
        connection_id=connection_id,
        status="INITIATED",
        message="Authorization URL generated successfully. Redirect user to complete flow.",
    )


@_sub_router.post("/{app_name}/verify")
def verify_account(
    app_name: str,
    payload: Optional[VerifyConnectionRequest] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify or complete account connection after OAuth callback."""
    user_id = _extract_user_id(current_user)
    connection_id = payload.connection_id if payload else None
    success = verify_and_activate_connection(
        db=db,
        user_id=user_id,
        app_name=app_name,
        connection_id=connection_id,
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not verify connection for app '{app_name}'",
        )
    return {
        "success": True,
        "app_name": app_name,
        "message": f"Successfully activated {app_name} account.",
    }


@_sub_router.delete("/{app_name}", response_model=DisconnectResponse)
def disconnect_account(
    app_name: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Disconnect and revoke an active connected app for the current user."""
    user_id = _extract_user_id(current_user)
    success = disconnect_user_account(
        db=db,
        user_id=user_id,
        app_name=app_name,
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Account '{app_name}' is not connected or already disconnected.",
        )
    return DisconnectResponse(
        success=True,
        app_name=app_name,
        message=f"Account '{app_name}' was successfully disconnected and revoked.",
    )


# Export router registered under both /api/accounts and /accounts aliases
router = APIRouter()
router.include_router(_sub_router, prefix="/api/accounts")
router.include_router(_sub_router, prefix="/accounts")
