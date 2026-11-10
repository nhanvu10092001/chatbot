"""FastAPI router for User-Managed Model Context Protocol (MCP) Servers."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.schemas.mcp import (
    CreateMCPServerRequest,
    MCPServerResponse,
    TestMCPServerRequest,
    ToggleServerRequest,
    ToggleToolRequest,
    UpdateMCPServerRequest,
)
from app.services.mcp_service import (
    create_user_mcp_server_db,
    delete_user_mcp_server_db,
    fetch_mcp_tools,
    get_user_mcp_server_db,
    list_user_mcp_servers_db,
    serialize_mcp_server,
    sync_user_mcp_server_db,
    toggle_user_mcp_server_db,
    toggle_user_mcp_tool_db,
    update_user_mcp_server_db,
)

logger = logging.getLogger("BE.routers.mcp_router")

router = APIRouter(prefix="/api/user/mcp-servers", tags=["mcp-servers"])


@router.get("", response_model=List[MCPServerResponse])
async def list_mcp_servers(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all MCP servers configured by the current user."""
    user_id = str(current_user["id"])
    servers = list_user_mcp_servers_db(user_id=user_id, db=db)
    return [serialize_mcp_server(s) for s in servers]


@router.post("/test")
async def test_mcp_server_connection(
    request: TestMCPServerRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Test connecting to a draft MCP server configuration without saving it."""
    role = current_user.get("role") or "user"
    if request.transport_type == "stdio" and role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="stdio transport is restricted to Admin users for system security.",
        )

    try:
        tools = await fetch_mcp_tools(
            transport_type=request.transport_type,
            url=request.url,
            command=request.command,
            args=request.args,
            headers=request.headers,
            timeout=10.0,
        )
        return {
            "success": True,
            "message": f"Connected successfully! Found {len(tools)} tool(s).",
            "tools_count": len(tools),
            "tools": tools,
        }
    except Exception as exc:
        logger.info(f"Test connection failed: {exc}")
        return {
            "success": False,
            "message": f"Connection failed: {str(exc)}",
            "tools_count": 0,
            "tools": [],
        }


@router.post("", response_model=MCPServerResponse, status_code=status.HTTP_201_CREATED)
async def create_mcp_server(
    request: CreateMCPServerRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new MCP server and auto-discover its tools."""
    user_id = str(current_user["id"])
    role = current_user.get("role") or "user"

    if request.transport_type == "stdio" and role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="stdio transport is restricted to Admin users for system security.",
        )

    try:
        server = await create_user_mcp_server_db(user_id=user_id, data=request, db=db)
        return serialize_mcp_server(server)
    except Exception as exc:
        logger.error(f"Failed to create MCP server for user {user_id}: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create MCP server: {str(exc)}",
        )


@router.get("/{server_id}", response_model=MCPServerResponse)
async def get_mcp_server(
    server_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get details of a specific MCP server."""
    user_id = str(current_user["id"])
    server = get_user_mcp_server_db(user_id=user_id, server_id=server_id, db=db)
    if not server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MCP server not found.",
        )
    return serialize_mcp_server(server)


@router.put("/{server_id}", response_model=MCPServerResponse)
async def update_mcp_server(
    server_id: str,
    request: UpdateMCPServerRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update an existing MCP server configuration and optionally re-sync tools."""
    user_id = str(current_user["id"])
    role = current_user.get("role") or "user"

    if request.transport_type == "stdio" and role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="stdio transport is restricted to Admin users for system security.",
        )

    server = await update_user_mcp_server_db(
        user_id=user_id, server_id=server_id, data=request, db=db
    )
    if not server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MCP server not found.",
        )
    return serialize_mcp_server(server)


@router.delete("/{server_id}")
async def delete_mcp_server(
    server_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete an MCP server."""
    user_id = str(current_user["id"])
    success = delete_user_mcp_server_db(user_id=user_id, server_id=server_id, db=db)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MCP server not found.",
        )
    return {"success": True, "message": "MCP server deleted successfully."}


@router.post("/{server_id}/sync")
async def sync_mcp_server(
    server_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Query the remote server and refresh tools_cache in database."""
    user_id = str(current_user["id"])
    success, message, server = await sync_user_mcp_server_db(
        user_id=user_id, server_id=server_id, db=db
    )
    if not server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MCP server not found.",
        )
    return {
        "success": success,
        "message": message,
        "server": serialize_mcp_server(server),
    }


@router.patch("/{server_id}/toggle", response_model=MCPServerResponse)
async def toggle_mcp_server(
    server_id: str,
    request: ToggleServerRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Toggle an MCP server active or inactive."""
    user_id = str(current_user["id"])
    server = toggle_user_mcp_server_db(
        user_id=user_id, server_id=server_id, is_active=request.is_active, db=db
    )
    if not server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MCP server not found.",
        )
    return serialize_mcp_server(server)


@router.patch("/{server_id}/tools/{tool_name}/toggle", response_model=MCPServerResponse)
async def toggle_mcp_tool(
    server_id: str,
    tool_name: str,
    request: ToggleToolRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Toggle a specific tool enabled or disabled within an MCP server."""
    user_id = str(current_user["id"])
    server = toggle_user_mcp_tool_db(
        user_id=user_id,
        server_id=server_id,
        tool_name=tool_name,
        is_enabled=request.is_enabled,
        db=db,
    )
    if not server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MCP server not found.",
        )
    return serialize_mcp_server(server)
