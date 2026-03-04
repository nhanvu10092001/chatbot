"""LLM Utils MCP IO - IO tools package for MCP providing file system and data operations."""

from llm_utils_core import TaskPlugin
from llm_utils_mcp import MCPServer, ServerConfig

from .tools import (
    FileReadTool,
    FileWriteTool,
    FileAppendTool,
    FileDeleteTool,
    DirectoryListTool,
    DirectoryCreateTool,
    DirectoryDeleteTool,
    FileCopyTool,
    FileMoveTool,
    FileExistsTool,
    FileInfoTool,
    PathJoinTool,
    PathSplitTool,
    WorkingDirectoryTool,
    ChangeDirectoryTool,
    FindFilesTool,
    FilePermissionsTool,
    DiskUsageTool,
    TemporaryFileTool,
    TemporaryDirectoryTool,
)

__version__ = "0.1.0"

__all__ = [
    # File operations
    "FileReadTool",
    "FileWriteTool",
    "FileAppendTool",
    "FileDeleteTool",
    "FileCopyTool",
    "FileMoveTool",
    "FileExistsTool",
    "FileInfoTool",
    "FilePermissionsTool",
    # Directory operations
    "DirectoryListTool",
    "DirectoryCreateTool",
    "DirectoryDeleteTool",
    "WorkingDirectoryTool",
    "ChangeDirectoryTool",
    "FindFilesTool",
    "DiskUsageTool",
    # Path operations
    "PathJoinTool",
    "PathSplitTool",
    # Temporary operations
    "TemporaryFileTool",
    "TemporaryDirectoryTool",
    # Plugin integration
    "MCPIOToolsPlugin",
]


class MCPIOToolsPlugin(TaskPlugin):
    """Plugin implementation for integrating IO tools with llm-utils-core plugin system."""

    def name(self) -> str:
        """Return the name of the plugin."""
        return "mcp_io_tools"

    def run(self, context: dict) -> dict:
        """Execute the plugin task synchronously.

        Args:
            context: Plugin execution context containing server configuration

        Returns:
            dict: Plugin execution result with server and tools information
        """
        try:
            # Extract server configuration from context
            server_config = ServerConfig(
                name=context.get("server_name", "mcp_io_server"),
                description=context.get("server_description", "MCP IO Tools Server"),
                version=context.get("server_version", "1.0.0"),
                host=context.get("host", "localhost"),
                port=context.get("port", 8001),
                debug=context.get("debug", False),
            )

            # Create MCP server
            server = MCPServer(server_config)

            # Add all IO tools
            io_tools = [
                FileReadTool(),
                FileWriteTool(),
                FileAppendTool(),
                FileDeleteTool(),
                DirectoryListTool(),
                DirectoryCreateTool(),
                DirectoryDeleteTool(),
                FileCopyTool(),
                FileMoveTool(),
                FileExistsTool(),
                FileInfoTool(),
                PathJoinTool(),
                PathSplitTool(),
                WorkingDirectoryTool(),
                ChangeDirectoryTool(),
                FindFilesTool(),
                FilePermissionsTool(),
                DiskUsageTool(),
                TemporaryFileTool(),
                TemporaryDirectoryTool(),
            ]

            # Add tools based on context selection
            selected_tools = context.get("tools", "all")
            if selected_tools == "all":
                tools_to_add = io_tools
            elif isinstance(selected_tools, list):
                # Filter tools by name
                tools_to_add = [
                    tool for tool in io_tools if tool.name in selected_tools
                ]
            else:
                tools_to_add = io_tools

            # Add tools synchronously
            for tool in tools_to_add:
                server.add_tool_sync(tool)

            # Return server information
            return {
                "status": "success",
                "server_info": server.get_server_info(),
                "tools_added": [tool.name for tool in tools_to_add],
                "export_capabilities": {
                    "fastmcp": True,
                    "langchain_structured": True,
                    "langchain_mcp_adapter": True,
                },
            }

        except Exception as e:
            return {"status": "error", "error": str(e), "error_type": type(e).__name__}

    async def arun(self, context: dict) -> dict:
        """Execute the plugin task asynchronously.

        Args:
            context: Plugin execution context containing server configuration

        Returns:
            dict: Plugin execution result with server and tools information
        """
        try:
            # Extract server configuration from context
            server_config = ServerConfig(
                name=context.get("server_name", "mcp_io_server"),
                description=context.get("server_description", "MCP IO Tools Server"),
                version=context.get("server_version", "1.0.0"),
                host=context.get("host", "localhost"),
                port=context.get("port", 8001),
                debug=context.get("debug", False),
            )

            # Create MCP server
            server = MCPServer(server_config)

            # Add all IO tools
            io_tools = [
                FileReadTool(),
                FileWriteTool(),
                FileAppendTool(),
                FileDeleteTool(),
                DirectoryListTool(),
                DirectoryCreateTool(),
                DirectoryDeleteTool(),
                FileCopyTool(),
                FileMoveTool(),
                FileExistsTool(),
                FileInfoTool(),
                PathJoinTool(),
                PathSplitTool(),
                WorkingDirectoryTool(),
                ChangeDirectoryTool(),
                FindFilesTool(),
                FilePermissionsTool(),
                DiskUsageTool(),
                TemporaryFileTool(),
                TemporaryDirectoryTool(),
            ]

            # Add tools based on context selection
            selected_tools = context.get("tools", "all")
            if selected_tools == "all":
                tools_to_add = io_tools
            elif isinstance(selected_tools, list):
                # Filter tools by name
                tools_to_add = [
                    tool for tool in io_tools if tool.name in selected_tools
                ]
            else:
                tools_to_add = io_tools

            # Add tools asynchronously
            for tool in tools_to_add:
                await server.add_tool(tool)

            # Return server information
            return {
                "status": "success",
                "server_info": server.get_server_info(),
                "tools_added": [tool.name for tool in tools_to_add],
                "export_capabilities": {
                    "fastmcp": True,
                    "langchain_structured": True,
                    "langchain_mcp_adapter": True,
                },
            }

        except Exception as e:
            return {"status": "error", "error": str(e), "error_type": type(e).__name__}
