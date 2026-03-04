"""Path operation tools for MCP IO package."""

from pathlib import Path
from typing import Any, Dict

from llm_utils_mcp import BaseTool, ToolParameter


class PathJoinTool(BaseTool):
    """Tool for joining path components."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="base_path",
                type=str,
                description="Base path component",
                required=True,
            ),
            ToolParameter(
                name="path_components",
                type=list,
                description="List of path components to join",
                required=True,
            ),
            ToolParameter(
                name="normalize",
                type=bool,
                description="Normalize the resulting path (default: True)",
                required=False,
            ),
        ]

        super().__init__(
            name="path_join",
            description="Join path components into a single path",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        base_path = kwargs["base_path"]
        path_components = kwargs["path_components"]
        normalize = kwargs.get("normalize", True)

        if not isinstance(path_components, list):
            raise ValueError("path_components must be a list")

        # Start with base path
        path = Path(base_path)

        # Join all components
        for component in path_components:
            if not isinstance(component, str):
                raise ValueError(
                    f"Path component must be string, got {type(component)}"
                )
            path = path / component

        # Normalize if requested
        if normalize:
            path = path.resolve()

        return {
            "base_path": base_path,
            "components": path_components,
            "joined_path": str(path),
            "absolute_path": str(path.absolute()),
            "normalized": normalize,
            "exists": path.exists(),
            "is_absolute": path.is_absolute(),
        }


class PathSplitTool(BaseTool):
    """Tool for splitting paths into components."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path", type=str, description="Path to split", required=True
            )
        ]

        super().__init__(
            name="path_split",
            description="Split a path into its components",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]

        path = Path(file_path)

        # Get all path components
        parts = list(path.parts)

        # Get parent and name
        parent = path.parent
        name = path.name

        # Get stem and suffix for files
        stem = path.stem
        suffix = path.suffix
        suffixes = path.suffixes

        # Get drive and root (for Windows compatibility)
        drive = path.drive if hasattr(path, "drive") else ""
        root = path.root

        return {
            "original_path": file_path,
            "absolute_path": str(path.absolute()),
            "parts": parts,
            "parent": str(parent),
            "name": name,
            "stem": stem,
            "suffix": suffix,
            "suffixes": suffixes,
            "drive": drive,
            "root": root,
            "is_absolute": path.is_absolute(),
            "exists": path.exists(),
        }
