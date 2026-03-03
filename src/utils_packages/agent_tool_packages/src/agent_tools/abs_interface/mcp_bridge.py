"""MCPToolBridge — Adapter Pattern for MCP server tools.

Wraps MCP server tools (FastMCP protocol) into the same ServiceToolRegistry
so they sit alongside interface-based tools seamlessly.
"""

from typing import Any

from langchain_core.tools import StructuredTool


class MCPToolBridge:
    """Auto-wrap all MCP server tools into ServiceToolRegistry.

    Usage:
        await MCPToolBridge.register_all(
            mcp_url="http://localhost:2211/sse",
            server_name="quotation",
        )
        # All MCP tools now available via ServiceToolRegistry.get_all_langchain_tools()
    """

    @classmethod
    async def register_all(
        cls,
        mcp_url: str,
        server_name: str = "mcp",
    ) -> list[StructuredTool]:
        """Connect to MCP server, fetch all tools, register them.

        Args:
            mcp_url: SSE endpoint of the MCP server.
            server_name: Logical name for the MCP server.

        Returns:
            List of LangChain StructuredTools that were registered.
        """
        from langchain_mcp_adapters.client import MultiServerMCPClient

        from ..core.registry import ServiceToolRegistry

        registered = []
        async with MultiServerMCPClient(
            {server_name: {"url": mcp_url, "transport": "sse"}}
        ) as client:
            for tool in client.get_tools():
                ServiceToolRegistry.register_raw(tool)
                registered.append(tool)

        return registered
