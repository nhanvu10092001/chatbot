"""Asynchronous MCP Tool Client & LangChain StructuredTool Proxy.

Offloads all heavy Agent Tool executions (Hybrid RAG + Cross-Encoder Reranking,
OpenCLIP Image Search, Vision LLM Inspection, Web Search/Scraping, Sandboxed Calculator,
and Persistent User Memory / Daily Tasks) from the FastAPI `backend` API server to the
dedicated `mcp-server` microservice over non-blocking HTTP/JSON-RPC (MCP `tools/call`),
while preserving per-turn Zero-Trust `RunnableConfig` (`user_id`, `selected_file_ids`,
`strict_empty_file_scope`).
"""

import asyncio
import inspect
import json
import logging
import uuid
from typing import Any, Callable, Dict, List, Optional

import httpx
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool

try:
    from langfuse.decorators import observe, langfuse_context
except ImportError:
    def observe(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator
    langfuse_context = None

from app.config import settings
from app.services.citation_context import set_turn_citations

logger = logging.getLogger("BE.agent.tools.mcp_client")

# Shared async HTTP client per event loop for non-blocking connection pooling to mcp-server
_async_clients: Dict[int, httpx.AsyncClient] = {}


def _get_async_http_client() -> httpx.AsyncClient:
    """Return an event-loop-bound httpx.AsyncClient with connection pooling."""
    try:
        loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        loop_id = 0

    client = _async_clients.get(loop_id)
    if client is None or client.is_closed:
        timeout = httpx.Timeout(
            timeout=float(getattr(settings, "mcp_timeout", 300.0)),
            connect=5.0,
        )
        limits = httpx.Limits(max_keepalive_connections=20, max_connections=100)
        client = httpx.AsyncClient(timeout=timeout, limits=limits)
        _async_clients[loop_id] = client
    return client


def _extract_serializable_configurable(config: Optional[RunnableConfig]) -> Dict[str, Any]:
    """Extract safe, JSON-serializable per-turn security and scoping context from RunnableConfig."""
    if not config or not isinstance(config, dict):
        return {
            "strict_empty_file_scope": getattr(settings, "strict_empty_file_scope", True),
        }

    cfg = config.get("configurable") or {}
    if not isinstance(cfg, dict):
        return {
            "strict_empty_file_scope": getattr(settings, "strict_empty_file_scope", True),
        }

    allowed_keys = (
        "user_id",
        "selected_file_ids",
        "thread_file_ids",
        "thread_id",
        "strict_empty_file_scope",
        "session_id",
        "model_id",
        "project_id",
        "thinking_mode",
        "response_style",
    )
    serializable: Dict[str, Any] = {}
    for k in allowed_keys:
        if k in cfg:
            val = cfg[k]
            if isinstance(val, (str, int, float, bool, list, dict, type(None))):
                serializable[k] = val

    if "strict_empty_file_scope" not in serializable:
        serializable["strict_empty_file_scope"] = getattr(
            settings, "strict_empty_file_scope", True
        )
    return serializable


def _extract_mcp_result_text(response_data: Dict[str, Any]) -> str:
    """Extract clean string output from an MCP JSON-RPC `tools/call` response."""
    if "error" in response_data and response_data["error"]:
        err = response_data["error"]
        if isinstance(err, dict):
            return json.dumps({"error": err.get("message") or str(err)}, ensure_ascii=False)
        return json.dumps({"error": str(err)}, ensure_ascii=False)

    result = response_data.get("result", response_data)
    if isinstance(result, str):
        return result

    if isinstance(result, dict):
        # Standard MCP CallToolResult format: {"content": [{"type": "text", "text": "..."}], "isError": false}
        content_list = result.get("content")
        if isinstance(content_list, list):
            texts: List[str] = []
            for item in content_list:
                if isinstance(item, dict) and item.get("type") == "text":
                    texts.append(str(item.get("text", "")))
                elif isinstance(item, str):
                    texts.append(item)
            if texts:
                return "\n".join(texts)
        if isinstance(content_list, str):
            return content_list
        if "output" in result:
            return str(result["output"])

    return json.dumps(result, ensure_ascii=False)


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


async def _invoke_local_fallback_async(
    local_tool: StructuredTool,
    arguments: Dict[str, Any],
    config: Optional[RunnableConfig],
) -> str:
    """Fallback to local tool execution in a worker thread if MCP server is offline."""
    if local_tool.coroutine is not None:
        if _accepts_config_param(local_tool.coroutine):
            return await local_tool.coroutine(config=config, **arguments)
        return await local_tool.coroutine(**arguments)
    if local_tool.func is not None:
        if _accepts_config_param(local_tool.func):
            return await asyncio.to_thread(local_tool.func, config=config, **arguments)
        return await asyncio.to_thread(local_tool.func, **arguments)
    raise RuntimeError(f"Tool '{local_tool.name}' has no executable implementation.")


def _invoke_local_fallback_sync(
    local_tool: StructuredTool,
    arguments: Dict[str, Any],
    config: Optional[RunnableConfig],
) -> str:
    """Synchronous fallback to local tool execution if MCP server is offline."""
    if local_tool.func is not None:
        if _accepts_config_param(local_tool.func):
            return local_tool.func(config=config, **arguments)
        return local_tool.func(**arguments)
    raise RuntimeError(f"Tool '{local_tool.name}' has no sync implementation.")


@observe(name="tool_call_async", as_type="span")
async def call_mcp_tool_async(
    tool_name: str,
    arguments: Dict[str, Any],
    config: Optional[RunnableConfig] = None,
    fallback_tool: Optional[StructuredTool] = None,
) -> str:
    """Execute a tool remotely on `mcp-server` via non-blocking async HTTP/JSON-RPC."""
    if langfuse_context:
        try:
            langfuse_context.update_current_observation(
                name=f"tool:{tool_name}",
                input=arguments,
                metadata={"tool_name": tool_name, "mode": "mcp_async"},
            )
        except Exception:
            pass

    mcp_base = getattr(settings, "mcp_server_url", None)
    if not mcp_base:
        raise RuntimeError("MCP_SERVER_URL is not configured. Set the MCP_SERVER_URL environment variable.")
    mcp_base = mcp_base.rstrip("/")
    endpoint = f"{mcp_base}/mcp/tools/call"
    configurable = _extract_serializable_configurable(config)

    rpc_payload = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments,
            "_meta": {
                "configurable": configurable,
            },
        },
    }

    try:
        client = _get_async_http_client()
        resp = await client.post(endpoint, json=rpc_payload)
        resp.raise_for_status()
        data = resp.json()
        result_text = _extract_mcp_result_text(data)

        res_obj = data.get("result", {})
        if isinstance(res_obj, dict):
            meta = res_obj.get("_meta", {})
            if isinstance(meta, dict) and "citations" in meta and meta["citations"]:
                set_turn_citations(meta["citations"])

        if langfuse_context:
            try:
                out_sample = result_text if len(result_text) <= 5000 else result_text[:5000] + "... [truncated]"
                langfuse_context.update_current_observation(output=out_sample)
            except Exception:
                pass
        return result_text
    except Exception as exc:
        if getattr(settings, "mcp_fallback_local", True) and fallback_tool is not None:
            logger.warning(
                f"MCP Server ({endpoint}) unreachable for tool '{tool_name}' ({exc}); "
                "falling back to local non-blocking execution."
            )
            fallback_res = await _invoke_local_fallback_async(fallback_tool, arguments, config)
            if langfuse_context:
                try:
                    out_sample = fallback_res if len(fallback_res) <= 5000 else fallback_res[:5000] + "... [truncated]"
                    langfuse_context.update_current_observation(
                        output=out_sample,
                        metadata={"mode": "local_fallback", "mcp_error": str(exc)},
                    )
                except Exception:
                    pass
            return fallback_res
        logger.error(f"MCP tool execution failed for '{tool_name}' at {endpoint}: {exc}")
        err_msg = json.dumps(
            {"error": f"MCP Server tool '{tool_name}' execution failed: {str(exc)}"},
            ensure_ascii=False,
        )
        if langfuse_context:
            try:
                langfuse_context.update_current_observation(
                    output=err_msg,
                    metadata={"error": str(exc), "status": "failed"},
                )
            except Exception:
                pass
        return err_msg


@observe(name="tool_call_sync", as_type="span")
def call_mcp_tool_sync(
    tool_name: str,
    arguments: Dict[str, Any],
    config: Optional[RunnableConfig] = None,
    fallback_tool: Optional[StructuredTool] = None,
) -> str:
    """Execute a tool remotely on `mcp-server` via synchronous HTTP/JSON-RPC."""
    if langfuse_context:
        try:
            langfuse_context.update_current_observation(
                name=f"tool:{tool_name}",
                input=arguments,
                metadata={"tool_name": tool_name, "mode": "mcp_sync"},
            )
        except Exception:
            pass

    mcp_base = getattr(settings, "mcp_server_url", None)
    if not mcp_base:
        raise RuntimeError("MCP_SERVER_URL is not configured. Set the MCP_SERVER_URL environment variable.")
    mcp_base = mcp_base.rstrip("/")
    endpoint = f"{mcp_base}/mcp/tools/call"
    configurable = _extract_serializable_configurable(config)

    rpc_payload = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments,
            "_meta": {
                "configurable": configurable,
            },
        },
    }

    try:
        timeout = httpx.Timeout(
            timeout=float(getattr(settings, "mcp_timeout", 300.0)),
            connect=5.0,
        )
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(endpoint, json=rpc_payload)
            resp.raise_for_status()
            data = resp.json()
            result_text = _extract_mcp_result_text(data)

            res_obj = data.get("result", {})
            if isinstance(res_obj, dict):
                meta = res_obj.get("_meta", {})
                if isinstance(meta, dict) and "citations" in meta and meta["citations"]:
                    set_turn_citations(meta["citations"])

            if langfuse_context:
                try:
                    out_sample = result_text if len(result_text) <= 5000 else result_text[:5000] + "... [truncated]"
                    langfuse_context.update_current_observation(output=out_sample)
                except Exception:
                    pass
            return result_text
    except Exception as exc:
        if getattr(settings, "mcp_fallback_local", True) and fallback_tool is not None:
            logger.warning(
                f"MCP Server ({endpoint}) unreachable for sync tool '{tool_name}' ({exc}); "
                "falling back to local execution."
            )
            fallback_res = _invoke_local_fallback_sync(fallback_tool, arguments, config)
            if langfuse_context:
                try:
                    out_sample = fallback_res if len(fallback_res) <= 5000 else fallback_res[:5000] + "... [truncated]"
                    langfuse_context.update_current_observation(
                        output=out_sample,
                        metadata={"mode": "local_fallback", "mcp_error": str(exc)},
                    )
                except Exception:
                    pass
            return fallback_res
        logger.error(f"MCP sync tool execution failed for '{tool_name}' at {endpoint}: {exc}")
        err_msg = json.dumps(
            {"error": f"MCP Server tool '{tool_name}' execution failed: {str(exc)}"},
            ensure_ascii=False,
        )
        if langfuse_context:
            try:
                langfuse_context.update_current_observation(
                    output=err_msg,
                    metadata={"error": str(exc), "status": "failed"},
                )
            except Exception:
                pass
        return err_msg


def wrap_tool_as_mcp_proxy(local_tool: StructuredTool) -> StructuredTool:
    """Wrap a local LangChain StructuredTool so its execution is offloaded to the MCP Server."""
    tool_name = local_tool.name

    async def _mcp_proxy_coro(config: RunnableConfig = None, **kwargs: Any) -> str:
        return await call_mcp_tool_async(
            tool_name=tool_name,
            arguments=kwargs,
            config=config,
            fallback_tool=local_tool,
        )

    def _mcp_proxy_sync(config: RunnableConfig = None, **kwargs: Any) -> str:
        return call_mcp_tool_sync(
            tool_name=tool_name,
            arguments=kwargs,
            config=config,
            fallback_tool=local_tool,
        )

    _mcp_proxy_coro.__name__ = f"{tool_name}_mcp_async"
    _mcp_proxy_sync.__name__ = f"{tool_name}_mcp_sync"

    return StructuredTool.from_function(
        func=_mcp_proxy_sync,
        coroutine=_mcp_proxy_coro,
        name=local_tool.name,
        description=local_tool.description,
        args_schema=local_tool.args_schema,
    )
