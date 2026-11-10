"""Pydantic schemas for Connected Accounts and Composio Integrations."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class IntegrationAppInfo(BaseModel):
    """Information and connection state of an integration app."""

    app_name: str = Field(..., description="Unique slug for the app (e.g., 'gmail')")
    display_name: str = Field(..., description="Human-friendly name (e.g., 'Gmail')")
    category: str = Field(..., description="Integration category (e.g., 'Google Workspace')")
    description: str = Field(..., description="Short description of capabilities")
    icon: str = Field(..., description="Icon identifier or SVG name")
    is_connected: bool = Field(False, description="Whether the current user has connected this app")
    account_identifier: Optional[str] = Field(None, description="Connected email or username")
    connected_at: Optional[str] = Field(None, description="ISO timestamp of connection")
    status: Optional[str] = Field(None, description="Connection status ('ACTIVE', 'EXPIRED')")


class IntegrationListResponse(BaseModel):
    """List of available integration apps."""

    apps: List[IntegrationAppInfo]


class ConnectAccountRequest(BaseModel):
    """Request to initiate connection with a 3rd-party provider."""

    callback_url: Optional[str] = Field(None, description="Frontend callback URL after OAuth")


class ConnectAccountResponse(BaseModel):
    """Response containing authorization URL or direct connection state."""

    auth_url: Optional[str] = Field(None, description="OAuth consent URL for the user to approve")
    connection_id: Optional[str] = Field(None, description="Composio connection session ID")
    status: str = Field("INITIATED", description="Connection status")
    message: Optional[str] = None


class VerifyConnectionRequest(BaseModel):
    """Request to verify/complete a connection after user returns from OAuth."""

    connection_id: Optional[str] = None


class DisconnectResponse(BaseModel):
    """Response after revoking/disconnecting an account."""

    success: bool
    app_name: str
    message: str
