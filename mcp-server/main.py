"""Dedicated Model Context Protocol (MCP) Tool Server Microservice (`mcp-server/main.py`).

Runs in its own isolated container (`graph_rag_mcp_server`, port 8003) outside the
main FastAPI `backend` API server so CPU-intensive and I/O-heavy agent tools
(Hybrid RAG + Cross-Encoder Reranking, OpenCLIP Image Search, Vision LLM Inspection,
Web Search/Scraping, Sandboxed Calculator, and Persistent User Memory / Daily Tasks)
never block the main API event loop or WebSocket chat stream.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import inspect
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Ensure both `/app/mcp-server` and `/app/BE` are on sys.path
_MCP_DIR = str(Path(__file__).resolve().parent)
_BE_DIR = str(Path(__file__).resolve().parent.parent / "BE")
for _p in (_MCP_DIR, _BE_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ["IS_MCP_SERVER"] = "1"

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool

from tools.catalog import TOOLS_CATALOG, get_mcp_server_tools
from app.services.file_storage import init_minio
from app.services.citation_context import (
    clear_turn_citations,
    get_turn_citations,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("mcp_server")

_TOOLS_MAP: Dict[str, StructuredTool] = {}


def _accepts_config_param(fn: Callable[..., Any]) -> bool:
    """Return True if `fn` accepts a `config` keyword argument or `**kwargs`."""
    try:
        sig = inspect.signature(fn)
        for name, param in sig.parameters.items():
            if name == "config":
                return True
            if param.kind == inspect.Parameter.VAR_KEYWORD:
                return True
    except Exception:
        pass
    return False


def _get_tools_map() -> Dict[str, StructuredTool]:
    """Lazily initialize and return the map of all 17 local StructuredTools in `mcp-server`."""
    global _TOOLS_MAP
    if not _TOOLS_MAP:
        tools = get_mcp_server_tools()
        _TOOLS_MAP = {t.name: t for t in tools}
        logger.info(f"MCP Server registered {len(_TOOLS_MAP)} tools: {list(_TOOLS_MAP.keys())}")
    return _TOOLS_MAP


def _get_tool_json_schema(tool: StructuredTool) -> Dict[str, Any]:
    """Extract JSON Schema for a StructuredTool's input arguments."""
    schema_cls = getattr(tool, "args_schema", None)
    if schema_cls is not None:
        if hasattr(schema_cls, "model_json_schema"):
            return schema_cls.model_json_schema()
        if hasattr(schema_cls, "schema"):
            return schema_cls.schema()
    return {"type": "object", "properties": {}}


def _validate_and_fill_defaults(tool: StructuredTool, raw_args: Dict[str, Any]) -> Dict[str, Any]:
    """Validate incoming tool arguments against `tool.args_schema` and populate default values."""
    schema_cls = getattr(tool, "args_schema", None)
    if schema_cls is not None and hasattr(schema_cls, "model_validate"):
        validated_obj = schema_cls.model_validate(raw_args or {})
        return {k: getattr(validated_obj, k) for k in schema_cls.model_fields}
    return dict(raw_args or {})


async def execute_mcp_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    configurable: Optional[Dict[str, Any]] = None,
) -> str:
    """Execute a registered tool inside `mcp-server` with per-turn RunnableConfig context."""
    tools_map = _get_tools_map()
    if tool_name not in tools_map:
        raise ValueError(f"Unknown MCP tool '{tool_name}'. Available tools: {list(tools_map.keys())}")

    tool = tools_map[tool_name]
    validated_args = _validate_and_fill_defaults(tool, arguments)
    run_config: RunnableConfig = {"configurable": dict(configurable or {})}

    t0 = time.perf_counter()
    uid = (configurable or {}).get("user_id")
    scoped_files = (configurable or {}).get("selected_file_ids")
    logger.info(
        f"[MCP Execute] tool='{tool_name}' user_id='{uid}' scoped_files={scoped_files} args={list(validated_args.keys())}"
    )

    if tool.coroutine is not None:
        if _accepts_config_param(tool.coroutine):
            res = await tool.coroutine(config=run_config, **validated_args)
        else:
            res = await tool.coroutine(**validated_args)
    elif tool.func is not None:
        if _accepts_config_param(tool.func):
            res = await asyncio.to_thread(tool.func, config=run_config, **validated_args)
        else:
            res = await asyncio.to_thread(tool.func, **validated_args)
    else:
        raise RuntimeError(f"Tool '{tool_name}' has no callable implementation.")

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    logger.info(f"[MCP Complete] tool='{tool_name}' completed in {elapsed_ms}ms")
    return res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)


def _create_official_mcp_server():
    try:
        from mcp.server.mcpserver import MCPServer

        srv = MCPServer(
            name="graph-rag-mcp-server",
            description="Dedicated MCP Tool Server for SOTA Agentic RAG, Multimodal Vision, Web & Daily Agent Tools",
            version="1.0.0",
        )
        for t in get_mcp_server_tools():
            t_name = t.name
            t_desc = t.description

            async def _dynamic_mcp_handler(_tool_name: str = t_name, **kwargs: Any) -> str:
                return await execute_mcp_tool(_tool_name, kwargs, configurable={})

            _dynamic_mcp_handler.__name__ = t_name
            srv.tool(name=t_name, description=t_desc)(_dynamic_mcp_handler)
        return srv
    except Exception as e:
        logger.warning(f"Official MCP SDK server wrapper skipped: {e}")
        return None


mcp_server = _create_official_mcp_server()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database models, MinIO client, and tool registry on MCP server startup."""
    logger.info("=== Starting Dedicated MCP Tool Server Container (`mcp-server`) ===")
    try:
        import app.models  # noqa: F401
        init_minio()
    except Exception as e:
        logger.warning(f"MCP Server storage initialization warning: {e}")

    _get_tools_map()
    yield
    logger.info("=== Shutting down Dedicated MCP Tool Server Container (`mcp-server`) ===")


app = FastAPI(
    title="Graph RAG Dedicated MCP Tool Server",
    description="Standalone Model Context Protocol (MCP) Container for Agent Tools",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_private_network=True,
)


@app.get("/health")
async def health_check() -> Dict[str, Any]:
    """Healthcheck endpoint for Docker Compose and backend readiness probes."""
    tools_map = _get_tools_map()
    return {
        "status": "healthy",
        "service": "graph-rag-mcp-server",
        "container": "mcp-server",
        "protocol": "mcp/jsonrpc-2.0",
        "version": "1.0.0",
        "tools_count": len(tools_map),
        "tools": list(tools_map.keys()),
    }


@app.get("/mcp/tools/list")
@app.post("/mcp/tools/list")
async def list_mcp_tools() -> Dict[str, Any]:
    """Return all registered MCP tools and their JSON schemas (MCP `tools/list` format)."""
    tools_map = _get_tools_map()
    catalog_by_name = {item["name"]: item for item in TOOLS_CATALOG}
    tools_list: List[Dict[str, Any]] = []

    for name, tool in tools_map.items():
        cat_info = catalog_by_name.get(name, {})
        tools_list.append(
            {
                "name": name,
                "description": tool.description,
                "category": cat_info.get("category", "general"),
                "category_label": cat_info.get("category_label", "General"),
                "inputSchema": _get_tool_json_schema(tool),
            }
        )

    return {
        "jsonrpc": "2.0",
        "id": "tools-list",
        "result": {
            "tools": tools_list,
        },
    }


@app.post("/mcp/tools/call")
async def call_mcp_tool_endpoint(request: Request) -> Dict[str, Any]:
    """Execute a tool via MCP JSON-RPC 2.0 `tools/call` or direct REST payload."""
    body = await request.json()
    rpc_id = body.get("id", "mcp-call")

    if "params" in body and isinstance(body["params"], dict):
        params = body["params"]
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        meta = params.get("_meta") or {}
        configurable = meta.get("configurable") or params.get("context") or {}
    else:
        tool_name = body.get("name")
        arguments = body.get("arguments") or {}
        configurable = body.get("context") or body.get("configurable") or {}

    if not tool_name:
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {"code": -32602, "message": "Missing required parameter: 'name'"},
        }

    try:
        clear_turn_citations()
        output_text = await execute_mcp_tool(
            tool_name=str(tool_name),
            arguments=arguments if isinstance(arguments, dict) else {},
            configurable=configurable if isinstance(configurable, dict) else {},
        )

        res_meta: Dict[str, Any] = {}
        turn_cits = get_turn_citations()
        if turn_cits:
            res_meta["citations"] = turn_cits
            clear_turn_citations()

        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": output_text,
                    }
                ],
                "_meta": res_meta,
                "isError": False,
            },
        }
    except Exception as exc:
        logger.error(f"Error executing MCP tool '{tool_name}': {exc}", exc_info=True)
        err_msg = json.dumps(
            {"error": f"Tool '{tool_name}' failed on MCP server: {str(exc)}"},
            ensure_ascii=False,
        )
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": err_msg,
                    }
                ],
                "isError": True,
            },
        }


if mcp_server is not None and hasattr(mcp_server, "sse_app"):
    try:
        app.mount("/sse-mcp", mcp_server.sse_app())
    except Exception as e:
        logger.debug(f"Could not mount SSE MCP sub-app: {e}")
