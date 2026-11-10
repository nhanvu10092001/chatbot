"""Service layer for User-Managed Model Context Protocol (MCP) Servers.

Supports:
- Transport protocols: HTTP / Streamable HTTP, Server-Sent Events (SSE), and Sandboxed stdio.
- Discovering remote tool catalogs via JSON-RPC 2.0 `tools/list`.
- Executing remote tool calls via JSON-RPC 2.0 `tools/call`.
- Transforming MCP tools into native LangChain StructuredTools dynamically for LangGraph pairing.
- Multi-tenant isolation by user_id (UUIDv7).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shlex
import urllib.parse
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Type

import httpx
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, create_model
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.mcp import UserMCPServer
from app.schemas.mcp import (
    CreateMCPServerRequest,
    MCPServerResponse,
    UpdateMCPServerRequest,
)

logger = logging.getLogger("BE.services.mcp_service")

# Regex to sanitize slug names for tool identifiers
SLUG_CLEAN_RE = re.compile(r"[^a-zA-Z0-9_]")


def slugify_server_name(name: str) -> str:
    """Create a safe alphanumeric identifier prefix from server name."""
    s = SLUG_CLEAN_RE.sub("_", name.strip().lower())
    s = re.sub(r"_+", "_", s).strip("_")
    return s or "mcp"


def mask_sensitive_headers(headers: Optional[Dict[str, str]]) -> Dict[str, str]:
    """Mask authorization tokens and API keys in headers for secure frontend display."""
    if not headers:
        return {}
    masked = {}
    sensitive_keys = {"authorization", "api-key", "x-api-key", "token", "secret"}
    for k, v in headers.items():
        k_lower = k.lower()
        if any(sk in k_lower for sk in sensitive_keys) and isinstance(v, str):
            if len(v) > 8:
                masked[k] = f"{v[:4]}...{v[-4:]}"
            else:
                masked[k] = "****"
        else:
            masked[k] = v
    return masked


# ---------------------------------------------------------------------------
# Dynamic Pydantic Schema Builder
# ---------------------------------------------------------------------------

_JSON_TYPE_MAPPING = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


def build_pydantic_schema_from_json(model_name: str, schema_dict: Optional[Dict[str, Any]]) -> Type[BaseModel]:
    """Construct a dynamic Pydantic BaseModel from an MCP tool's JSON Schema."""
    if not schema_dict or not isinstance(schema_dict, dict):
        return create_model(model_name)

    properties = schema_dict.get("properties") or {}
    required_fields = set(schema_dict.get("required") or [])

    fields: Dict[str, Any] = {}
    for prop_name, prop_meta in properties.items():
        if not isinstance(prop_meta, dict):
            fields[prop_name] = (Optional[Any], None)
            continue

        raw_type = prop_meta.get("type")
        py_type = _JSON_TYPE_MAPPING.get(str(raw_type).lower(), Any)
        desc = prop_meta.get("description", "")
        default_val = prop_meta.get("default", None)

        if prop_name in required_fields:
            if default_val is not None:
                fields[prop_name] = (py_type, Field(default=default_val, description=desc))
            else:
                fields[prop_name] = (py_type, Field(..., description=desc))
        else:
            fields[prop_name] = (Optional[py_type], Field(default=default_val, description=desc))

    try:
        return create_model(model_name, **fields)
    except Exception as exc:
        logger.warning(f"Failed to generate dynamic Pydantic schema for {model_name}: {exc}. Fallback to generic.")
        return create_model(model_name)


# ---------------------------------------------------------------------------
# MCP Protocol Communication Layer (HTTP, SSE, Stdio)
# ---------------------------------------------------------------------------

async def _resolve_sse_post_endpoint(
    sse_url: str,
    headers: Dict[str, str],
    timeout: float = 10.0,
) -> str:
    """Connect to an MCP Server-Sent Events endpoint to discover the message POST URL."""
    async with httpx.AsyncClient(timeout=timeout) as client:
        req_headers = dict(headers or {})
        req_headers.setdefault("Accept", "text/event-stream")

        async with client.stream("GET", sse_url, headers=req_headers) as response:
            if response.status_code >= 400:
                raise RuntimeError(f"SSE endpoint returned HTTP {response.status_code}: {response.reason_phrase}")

            event_type = ""
            async for line in response.aiter_lines():
                line = line.strip()
                if line.startswith("event:"):
                    event_type = line[6:].strip()
                elif line.startswith("data:"):
                    data_str = line[5:].strip()
                    if event_type == "endpoint" or data_str.startswith("/") or data_str.startswith("http"):
                        # Found the endpoint!
                        return urllib.parse.urljoin(sse_url, data_str)
                    event_type = ""

    # Fallback to base URL if no endpoint event was received
    return sse_url


async def fetch_mcp_tools(
    transport_type: str,
    url: Optional[str] = None,
    command: Optional[str] = None,
    args: Optional[List[str]] = None,
    env: Optional[Dict[str, str]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 15.0,
) -> List[Dict[str, Any]]:
    """Query tools list from an MCP server via SSE, HTTP, or stdio."""
    args = args or []
    env = env or {}
    headers = headers or {}
    transport = (transport_type or "sse").lower()

    if transport in ("http", "streamable_http", "sse"):
        if not url:
            raise ValueError("URL is required for HTTP/SSE transport.")

        target_url = url
        if transport == "sse":
            try:
                target_url = await _resolve_sse_post_endpoint(url, headers, timeout=min(timeout, 8.0))
            except Exception as sse_err:
                logger.info(f"SSE endpoint discovery on {url} gave ({sse_err}), trying direct HTTP JSON-RPC.")
                target_url = url

        rpc_payload = {
            "jsonrpc": "2.0",
            "id": "init-tools-list",
            "method": "tools/list",
            "params": {},
        }

        async with httpx.AsyncClient(timeout=timeout) as client:
            req_headers = dict(headers)
            req_headers.setdefault("Content-Type", "application/json")
            req_headers.setdefault("Accept", "application/json, text/event-stream")

            # Try primary target_url
            try:
                resp = await client.post(target_url, json=rpc_payload, headers=req_headers)
                if resp.status_code == 404 and not target_url.endswith("/mcp/tools/list"):
                    # Common variations for custom MCP server routes
                    for alt_suffix in ("/mcp/tools/list", "/tools/list", "/mcp"):
                        alt_url = urllib.parse.urljoin(url, alt_suffix)
                        alt_resp = await client.post(alt_url, json=rpc_payload, headers=req_headers)
                        if alt_resp.status_code == 200:
                            resp = alt_resp
                            break
            except httpx.RequestError as exc:
                raise RuntimeError(f"Failed to connect to MCP server at {target_url}: {exc}") from exc

            if resp.status_code >= 400:
                raise RuntimeError(f"MCP server returned HTTP {resp.status_code}: {resp.text[:300]}")

            try:
                data = resp.json()
            except Exception as e:
                raise RuntimeError(f"Invalid JSON response from MCP server: {resp.text[:300]}") from e

            # Standard MCP JSON-RPC format: {"result": {"tools": [...]}}
            result = data.get("result") or data
            raw_tools = result.get("tools", [])
            if not isinstance(raw_tools, list):
                if isinstance(data, list):
                    raw_tools = data
                else:
                    raw_tools = []

            cleaned_tools = []
            for t in raw_tools:
                if not isinstance(t, dict):
                    continue
                t_name = t.get("name") or t.get("id")
                if not t_name:
                    continue
                cleaned_tools.append({
                    "name": str(t_name),
                    "description": t.get("description") or "",
                    "input_schema": t.get("inputSchema") or t.get("input_schema") or t.get("parameters") or {},
                    "is_enabled": True,
                })
            return cleaned_tools

    elif transport == "stdio":
        if not command:
            raise ValueError("Command is required for stdio transport.")

        full_cmd = [command] + list(args)
        proc = await asyncio.create_subprocess_exec(
            *full_cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            # 1. Initialize
            init_req = json.dumps({
                "jsonrpc": "2.0",
                "id": "1",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "llm-utils-client", "version": "1.0"},
                },
            }) + "\n"
            proc.stdin.write(init_req.encode("utf-8"))
            await proc.stdin.drain()

            # Read initialize response
            init_line = await asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
            logger.debug(f"stdio MCP init response: {init_line.decode('utf-8', errors='ignore')[:200]}")

            # 2. tools/list
            list_req = json.dumps({
                "jsonrpc": "2.0",
                "id": "2",
                "method": "tools/list",
                "params": {},
            }) + "\n"
            proc.stdin.write(list_req.encode("utf-8"))
            await proc.stdin.drain()

            list_line = await asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
            data = json.loads(list_line.decode("utf-8"))
            result = data.get("result", {})
            raw_tools = result.get("tools", [])

            cleaned_tools = []
            for t in raw_tools:
                if not isinstance(t, dict):
                    continue
                cleaned_tools.append({
                    "name": t.get("name"),
                    "description": t.get("description", ""),
                    "input_schema": t.get("inputSchema") or t.get("parameters") or {},
                    "is_enabled": True,
                })
            return cleaned_tools
        finally:
            try:
                proc.terminate()
                await proc.wait()
            except Exception:
                pass

    raise ValueError(f"Unsupported transport type: {transport_type}")


async def call_mcp_tool(
    transport_type: str,
    url: Optional[str] = None,
    command: Optional[str] = None,
    args: Optional[List[str]] = None,
    env: Optional[Dict[str, str]] = None,
    headers: Optional[Dict[str, str]] = None,
    tool_name: str = "",
    arguments: Optional[Dict[str, Any]] = None,
    timeout: float = 60.0,
) -> str:
    """Execute a specific tool call remotely on an MCP server and return stringified result."""
    arguments = arguments or {}
    headers = headers or {}
    transport = (transport_type or "sse").lower()

    rpc_payload = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments,
        },
    }

    if transport in ("http", "streamable_http", "sse"):
        if not url:
            return json.dumps({"error": "MCP server URL is not configured."})

        target_url = url
        if transport == "sse":
            try:
                target_url = await _resolve_sse_post_endpoint(url, headers, timeout=min(timeout, 8.0))
            except Exception:
                target_url = url

        req_headers = dict(headers)
        req_headers.setdefault("Content-Type", "application/json")

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(target_url, json=rpc_payload, headers=req_headers)
                if resp.status_code == 404:
                    # Try alternative common MCP tool call paths
                    for alt_suffix in ("/mcp/tools/call", "/tools/call"):
                        alt_url = urllib.parse.urljoin(url, alt_suffix)
                        alt_resp = await client.post(alt_url, json=rpc_payload, headers=req_headers)
                        if alt_resp.status_code in (200, 400, 500):
                            resp = alt_resp
                            break

                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.error(f"Error calling MCP tool '{tool_name}' on {target_url}: {exc}")
            return json.dumps({"error": f"MCP tool execution failed: {str(exc)}"}, ensure_ascii=False)

        # Parse standard MCP result
        if "error" in data and data["error"]:
            err = data["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            return json.dumps({"error": msg}, ensure_ascii=False)

        result = data.get("result", data)
        if isinstance(result, str):
            return result
        if isinstance(result, dict):
            content_list = result.get("content")
            if isinstance(content_list, list):
                extracted = []
                for item in content_list:
                    if isinstance(item, dict) and item.get("type") == "text":
                        extracted.append(str(item.get("text", "")))
                    elif isinstance(item, str):
                        extracted.append(item)
                    else:
                        extracted.append(json.dumps(item, ensure_ascii=False))
                if extracted:
                    return "\n".join(extracted)
            if "output" in result:
                return str(result["output"])
            return json.dumps(result, ensure_ascii=False)

        return str(result)

    elif transport == "stdio":
        # Stdio execution for one-off tool call
        full_cmd = [command] + list(args or [])
        proc = await asyncio.create_subprocess_exec(
            *full_cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            # Initialize
            init_req = json.dumps({
                "jsonrpc": "2.0",
                "id": "1",
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "llm-utils", "version": "1.0"}},
            }) + "\n"
            proc.stdin.write(init_req.encode("utf-8"))
            await proc.stdin.drain()
            await asyncio.wait_for(proc.stdout.readline(), timeout=10.0)

            # Call tool
            proc.stdin.write((json.dumps(rpc_payload) + "\n").encode("utf-8"))
            await proc.stdin.drain()
            resp_line = await asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
            data = json.loads(resp_line.decode("utf-8"))
            result = data.get("result", data)
            return json.dumps(result, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"error": f"stdio MCP tool execution error: {exc}"}, ensure_ascii=False)
        finally:
            try:
                proc.terminate()
                await proc.wait()
            except Exception:
                pass

    return json.dumps({"error": f"Unsupported transport: {transport_type}"})


# ---------------------------------------------------------------------------
# Database Service Operations
# ---------------------------------------------------------------------------

def list_user_mcp_servers_db(user_id: str, db: Session) -> List[UserMCPServer]:
    """Retrieve all MCP servers configured by the user."""
    return (
        db.query(UserMCPServer)
        .filter(UserMCPServer.user_id == user_id)
        .order_by(UserMCPServer.created_at.desc())
        .all()
    )


def get_user_mcp_server_db(user_id: str, server_id: str, db: Session) -> Optional[UserMCPServer]:
    """Retrieve a specific MCP server owned by the user."""
    return (
        db.query(UserMCPServer)
        .filter(UserMCPServer.user_id == user_id, UserMCPServer.id == server_id)
        .first()
    )


async def create_user_mcp_server_db(
    user_id: str,
    data: CreateMCPServerRequest,
    db: Session,
) -> UserMCPServer:
    """Create a new user MCP server and optionally auto-sync tools immediately."""
    server = UserMCPServer(
        user_id=user_id,
        name=data.name.strip(),
        description=data.description,
        transport_type=data.transport_type,
        url=data.url.strip() if data.url else None,
        command=data.command.strip() if data.command else None,
        args=data.args,
        env=data.env,
        headers=data.headers,
        is_active=data.is_active,
        status="disconnected",
        tools_cache=[],
    )
    db.add(server)
    db.commit()
    db.refresh(server)

    if data.auto_sync:
        await sync_user_mcp_server_db(user_id=user_id, server_id=server.id, db=db)
        db.refresh(server)

    _invalidate_user_agent_graphs(user_id)
    return server


async def update_user_mcp_server_db(
    user_id: str,
    server_id: str,
    data: UpdateMCPServerRequest,
    db: Session,
) -> Optional[UserMCPServer]:
    """Update an existing MCP server configuration."""
    server = get_user_mcp_server_db(user_id=user_id, server_id=server_id, db=db)
    if not server:
        return None

    needs_sync = False
    if data.name is not None:
        server.name = data.name.strip()
    if data.description is not None:
        server.description = data.description
    if data.transport_type is not None and data.transport_type != server.transport_type:
        server.transport_type = data.transport_type
        needs_sync = True
    if data.url is not None and data.url.strip() != (server.url or ""):
        server.url = data.url.strip() or None
        needs_sync = True
    if data.command is not None and data.command.strip() != (server.command or ""):
        server.command = data.command.strip() or None
        needs_sync = True
    if data.args is not None:
        server.args = data.args
        needs_sync = True
    if data.headers is not None:
        server.headers = data.headers
        needs_sync = True
    if data.env is not None:
        server.env = data.env
        needs_sync = True
    if data.is_active is not None:
        server.is_active = data.is_active

    server.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(server)

    if needs_sync:
        await sync_user_mcp_server_db(user_id=user_id, server_id=server.id, db=db)
        db.refresh(server)

    _invalidate_user_agent_graphs(user_id)
    return server


def delete_user_mcp_server_db(user_id: str, server_id: str, db: Session) -> bool:
    """Delete an MCP server record."""
    server = get_user_mcp_server_db(user_id=user_id, server_id=server_id, db=db)
    if not server:
        return False
    db.delete(server)
    db.commit()
    _invalidate_user_agent_graphs(user_id)
    return True


def toggle_user_mcp_server_db(
    user_id: str,
    server_id: str,
    is_active: bool,
    db: Session,
) -> Optional[UserMCPServer]:
    """Toggle the active state of an MCP server."""
    server = get_user_mcp_server_db(user_id=user_id, server_id=server_id, db=db)
    if not server:
        return None
    server.is_active = is_active
    server.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(server)
    _invalidate_user_agent_graphs(user_id)
    return server


def toggle_user_mcp_tool_db(
    user_id: str,
    server_id: str,
    tool_name: str,
    is_enabled: bool,
    db: Session,
) -> Optional[UserMCPServer]:
    """Toggle the active state of an individual tool inside an MCP server."""
    server = get_user_mcp_server_db(user_id=user_id, server_id=server_id, db=db)
    if not server:
        return None

    current_cache = list(server.tools_cache or [])
    updated = False
    for t in current_cache:
        if t.get("name") == tool_name:
            t["is_enabled"] = is_enabled
            updated = True
            break

    if updated:
        server.tools_cache = current_cache
        server.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(server)
        _invalidate_user_agent_graphs(user_id)

    return server


async def sync_user_mcp_server_db(
    user_id: str,
    server_id: str,
    db: Session,
) -> Tuple[bool, str, Optional[UserMCPServer]]:
    """Test connection and refresh tools_cache from the remote MCP server."""
    server = get_user_mcp_server_db(user_id=user_id, server_id=server_id, db=db)
    if not server:
        return False, "Server not found.", None

    try:
        discovered_tools = await fetch_mcp_tools(
            transport_type=server.transport_type,
            url=server.url,
            command=server.command,
            args=server.args,
            env=server.env,
            headers=server.headers,
            timeout=15.0,
        )

        # Preserve user enabled/disabled preferences for known tools
        existing_pref = {
            t.get("name"): t.get("is_enabled", True)
            for t in (server.tools_cache or [])
            if isinstance(t, dict) and t.get("name")
        }

        updated_cache = []
        for t in discovered_tools:
            t_copy = dict(t)
            if t_copy["name"] in existing_pref:
                t_copy["is_enabled"] = existing_pref[t_copy["name"]]
            else:
                t_copy["is_enabled"] = True
            updated_cache.append(t_copy)

        server.tools_cache = updated_cache
        server.status = "connected"
        server.last_error = None
        server.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(server)
        _invalidate_user_agent_graphs(user_id)
        return True, f"Successfully synced {len(updated_cache)} tool(s).", server

    except Exception as exc:
        logger.warning(f"Failed to sync MCP server '{server.name}' ({server_id}): {exc}")
        server.status = "error"
        server.last_error = str(exc)
        server.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(server)
        return False, str(exc), server


# ---------------------------------------------------------------------------
# LangChain Dynamic StructuredTools Generation
# ---------------------------------------------------------------------------

def get_user_dynamic_mcp_tools(
    user_id: Optional[str] = None,
    enabled_tool_names: Optional[List[str]] = None,
    db: Optional[Session] = None,
) -> List[StructuredTool]:
    """Retrieve and wrap all active MCP tools for the given user as LangChain StructuredTools.

    Tools are prefixed with `mcp__{server_slug}__{tool_name}` to prevent name clashes.
    """
    if not user_id:
        return []

    owns_session = False
    if db is None:
        db = SessionLocal()
        owns_session = True

    try:
        active_servers = (
            db.query(UserMCPServer)
            .filter(
                UserMCPServer.user_id == user_id,
                UserMCPServer.is_active == True,
            )
            .all()
        )

        if not active_servers:
            return []

        whitelist_set = None
        if enabled_tool_names is not None and "*" not in enabled_tool_names:
            whitelist_set = {str(n).strip() for n in enabled_tool_names if str(n).strip()}

        structured_tools: List[StructuredTool] = []

        for srv in active_servers:
            srv_slug = slugify_server_name(srv.name)
            tools_list = srv.tools_cache or []
            if not isinstance(tools_list, list):
                continue

            for t_meta in tools_list:
                if not isinstance(t_meta, dict):
                    continue
                orig_tool_name = t_meta.get("name")
                if not orig_tool_name:
                    continue

                # Check if tool is enabled in server config
                if not t_meta.get("is_enabled", True):
                    continue

                exposed_tool_name = f"mcp__{srv_slug}__{orig_tool_name}"

                # Check turn whitelist if provided
                if whitelist_set is not None:
                    if exposed_tool_name not in whitelist_set and orig_tool_name not in whitelist_set:
                        continue

                tool_desc = t_meta.get("description") or f"MCP tool '{orig_tool_name}' from server '{srv.name}'."
                full_desc = f"[{srv.name}] {tool_desc}"
                input_schema = t_meta.get("input_schema") or {}

                # Create dynamic Pydantic schema
                model_cls_name = f"MCP_{srv_slug}_{orig_tool_name}_Input"
                pydantic_schema = build_pydantic_schema_from_json(model_cls_name, input_schema)

                # Capture closure variables safely
                _transport = srv.transport_type
                _url = srv.url
                _cmd = srv.command
                _args = list(srv.args or [])
                _env = dict(srv.env or {})
                _headers = dict(srv.headers or {})
                _tool_name = orig_tool_name

                async def _make_runner(
                    transport=_transport,
                    url=_url,
                    command=_cmd,
                    args=_args,
                    env=_env,
                    headers=_headers,
                    tool_name=_tool_name,
                ):
                    async def _run(**kwargs) -> str:
                        return await call_mcp_tool(
                            transport_type=transport,
                            url=url,
                            command=command,
                            args=args,
                            env=env,
                            headers=headers,
                            tool_name=tool_name,
                            arguments=kwargs,
                        )
                    return _run

                # We create an async runner closure
                coro_fn = asyncio.run(_make_runner()) if False else None

                # Cleaner async closure without asyncio.run
                def _create_coro(tr, u, c, a, e, h, tn):
                    async def _coroutine(**kwargs) -> str:
                        return await call_mcp_tool(
                            transport_type=tr,
                            url=u,
                            command=c,
                            args=a,
                            env=e,
                            headers=h,
                            tool_name=tn,
                            arguments=kwargs,
                        )
                    return _coroutine

                coro_fn = _create_coro(_transport, _url, _cmd, _args, _env, _headers, _tool_name)

                st = StructuredTool.from_function(
                    coroutine=coro_fn,
                    name=exposed_tool_name,
                    description=full_desc,
                    args_schema=pydantic_schema,
                )
                structured_tools.append(st)

        return structured_tools
    except Exception as exc:
        logger.error(f"Error compiling dynamic MCP tools for user '{user_id}': {exc}", exc_info=True)
        return []
    finally:
        if owns_session:
            db.close()


def _invalidate_user_agent_graphs(user_id: str) -> None:
    """Clear cached LangGraph graphs for the user so next chat turn recompiles with latest tools."""
    try:
        from app.agent.graph import _dynamic_graphs, _lock
        with _lock:
            keys_to_del = [k for k in _dynamic_graphs.keys() if k[0] == user_id]
            for k in keys_to_del:
                _dynamic_graphs.pop(k, None)
            if keys_to_del:
                logger.info(f"Invalidated {len(keys_to_del)} compiled graph(s) for user {user_id}")
    except Exception as e:
        logger.debug(f"Failed to clear dynamic graph cache: {e}")


def serialize_mcp_server(server: UserMCPServer) -> Dict[str, Any]:
    """Convert UserMCPServer ORM object to frontend JSON response with masked headers."""
    tools = server.tools_cache or []
    return {
        "id": server.id,
        "user_id": server.user_id,
        "name": server.name,
        "description": server.description,
        "transport_type": server.transport_type,
        "url": server.url,
        "command": server.command,
        "args": server.args or [],
        "headers": mask_sensitive_headers(server.headers),
        "is_active": server.is_active,
        "status": server.status,
        "last_error": server.last_error,
        "tools_cache": tools,
        "tools_count": len(tools),
        "created_at": server.created_at.isoformat() if server.created_at else None,
        "updated_at": server.updated_at.isoformat() if server.updated_at else None,
    }
