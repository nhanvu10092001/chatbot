"""Directory operation tools for MCP IO package."""

import os
import shutil
from pathlib import Path
from typing import Any, Dict

from llm_utils_mcp import BaseTool, ToolParameter


class DirectoryListTool(BaseTool):
    """Tool for listing directory contents."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="directory_path",
                type=str,
                description="Path to the directory to list",
                required=True,
            ),
            ToolParameter(
                name="recursive",
                type=bool,
                description="List contents recursively (default: False)",
                required=False,
            ),
            ToolParameter(
                name="include_hidden",
                type=bool,
                description="Include hidden files and directories (default: False)",
                required=False,
            ),
            ToolParameter(
                name="file_types_only",
                type=str,
                description="Filter by type: 'files', 'directories', or 'all' (default: 'all')",
                required=False,
            ),
        ]

        super().__init__(
            name="directory_list",
            description="List contents of a directory",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        directory_path = kwargs["directory_path"]
        recursive = kwargs.get("recursive", False)
        include_hidden = kwargs.get("include_hidden", False)
        file_types_only = kwargs.get("file_types_only", "all")

        path = Path(directory_path)

        if not path.exists():
            raise FileNotFoundError(f"Directory not found: {directory_path}")

        if not path.is_dir():
            raise ValueError(f"Path is not a directory: {directory_path}")

        items = []

        if recursive:
            for item in path.rglob("*" if include_hidden else "*"):
                if not include_hidden and item.name.startswith("."):
                    continue
                items.append(item)
        else:
            for item in path.iterdir():
                if not include_hidden and item.name.startswith("."):
                    continue
                items.append(item)

        # Filter by type
        if file_types_only == "files":
            items = [item for item in items if item.is_file()]
        elif file_types_only == "directories":
            items = [item for item in items if item.is_dir()]

        # Sort items
        items.sort(key=lambda x: (not x.is_dir(), x.name.lower()))

        result_items = []
        for item in items:
            stat_info = item.stat()
            result_items.append(
                {
                    "name": item.name,
                    "path": str(item.absolute()),
                    "relative_path": str(item.relative_to(path)),
                    "type": "directory" if item.is_dir() else "file",
                    "size": stat_info.st_size if item.is_file() else None,
                    "modified_time": stat_info.st_mtime,
                    "permissions": oct(stat_info.st_mode)[-3:],
                }
            )

        return {
            "directory_path": str(path.absolute()),
            "total_items": len(result_items),
            "files": len([item for item in result_items if item["type"] == "file"]),
            "directories": len(
                [item for item in result_items if item["type"] == "directory"]
            ),
            "items": result_items,
        }


class DirectoryCreateTool(BaseTool):
    """Tool for creating directories."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="directory_path",
                type=str,
                description="Path to the directory to create",
                required=True,
            ),
            ToolParameter(
                name="parents",
                type=bool,
                description="Create parent directories if they don't exist (default: True)",
                required=False,
            ),
            ToolParameter(
                name="exist_ok",
                type=bool,
                description="Don't raise error if directory already exists (default: True)",
                required=False,
            ),
        ]

        super().__init__(
            name="directory_create",
            description="Create a directory",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        directory_path = kwargs["directory_path"]
        parents = kwargs.get("parents", True)
        exist_ok = kwargs.get("exist_ok", True)

        path = Path(directory_path)

        if path.exists() and not exist_ok:
            raise FileExistsError(f"Directory already exists: {directory_path}")

        path.mkdir(parents=parents, exist_ok=exist_ok)

        return {
            "directory_path": str(path.absolute()),
            "created": True,
            "parents_created": parents,
        }


class DirectoryDeleteTool(BaseTool):
    """Tool for deleting directories."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="directory_path",
                type=str,
                description="Path to the directory to delete",
                required=True,
            ),
            ToolParameter(
                name="recursive",
                type=bool,
                description="Delete directory and all contents recursively (default: False)",
                required=False,
            ),
            ToolParameter(
                name="missing_ok",
                type=bool,
                description="Don't raise error if directory doesn't exist (default: False)",
                required=False,
            ),
        ]

        super().__init__(
            name="directory_delete",
            description="Delete a directory",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        directory_path = kwargs["directory_path"]
        recursive = kwargs.get("recursive", False)
        missing_ok = kwargs.get("missing_ok", False)

        path = Path(directory_path)

        if not path.exists():
            if missing_ok:
                return {
                    "directory_path": str(path.absolute()),
                    "deleted": False,
                    "reason": "Directory did not exist",
                }
            else:
                raise FileNotFoundError(f"Directory not found: {directory_path}")

        if not path.is_dir():
            raise ValueError(f"Path is not a directory: {directory_path}")

        if recursive:
            shutil.rmtree(path)
        else:
            try:
                path.rmdir()
            except OSError as e:
                if "Directory not empty" in str(e):
                    raise ValueError(
                        f"Directory not empty: {directory_path}. Use recursive=True to delete non-empty directories."
                    )
                raise

        return {
            "directory_path": str(path.absolute()),
            "deleted": True,
            "recursive": recursive,
        }


class WorkingDirectoryTool(BaseTool):
    """Tool for getting the current working directory."""

    def __init__(self):
        parameters = []

        super().__init__(
            name="working_directory",
            description="Get the current working directory",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        cwd = Path.cwd()

        return {
            "working_directory": str(cwd.absolute()),
            "exists": cwd.exists(),
            "is_directory": cwd.is_dir(),
        }


class ChangeDirectoryTool(BaseTool):
    """Tool for changing the current working directory."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="directory_path",
                type=str,
                description="Path to change to",
                required=True,
            )
        ]

        super().__init__(
            name="change_directory",
            description="Change the current working directory",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        directory_path = kwargs["directory_path"]

        path = Path(directory_path)
        old_cwd = Path.cwd()

        if not path.exists():
            raise FileNotFoundError(f"Directory not found: {directory_path}")

        if not path.is_dir():
            raise ValueError(f"Path is not a directory: {directory_path}")

        os.chdir(path)
        new_cwd = Path.cwd()

        return {
            "old_directory": str(old_cwd.absolute()),
            "new_directory": str(new_cwd.absolute()),
            "changed": True,
        }


class FindFilesTool(BaseTool):
    """Tool for finding files and directories by pattern."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="search_path",
                type=str,
                description="Path to search in",
                required=True,
            ),
            ToolParameter(
                name="pattern",
                type=str,
                description="Search pattern (supports wildcards like *.txt, **/*.py)",
                required=True,
            ),
            ToolParameter(
                name="case_sensitive",
                type=bool,
                description="Case sensitive search (default: False)",
                required=False,
            ),
            ToolParameter(
                name="file_types_only",
                type=str,
                description="Filter by type: 'files', 'directories', or 'all' (default: 'all')",
                required=False,
            ),
            ToolParameter(
                name="max_results",
                type=int,
                description="Maximum number of results to return (default: 100)",
                required=False,
            ),
        ]

        super().__init__(
            name="find_files",
            description="Find files and directories by pattern",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        search_path = kwargs["search_path"]
        pattern = kwargs["pattern"]
        case_sensitive = kwargs.get("case_sensitive", False)
        file_types_only = kwargs.get("file_types_only", "all")
        max_results = kwargs.get("max_results", 100)

        path = Path(search_path)

        if not path.exists():
            raise FileNotFoundError(f"Search path not found: {search_path}")

        if not path.is_dir():
            raise ValueError(f"Search path is not a directory: {search_path}")

        # Use glob for pattern matching
        if case_sensitive:
            matches = list(path.glob(pattern))
        else:
            # For case-insensitive search, we need to manually check
            matches = []
            for item in path.rglob("*"):
                if (
                    item.match(pattern.lower())
                    or item.name.lower().find(pattern.lower()) != -1
                ):
                    matches.append(item)

        # Filter by type
        if file_types_only == "files":
            matches = [item for item in matches if item.is_file()]
        elif file_types_only == "directories":
            matches = [item for item in matches if item.is_dir()]

        # Limit results
        matches = matches[:max_results]

        # Sort matches
        matches.sort(key=lambda x: (not x.is_dir(), x.name.lower()))

        result_items = []
        for item in matches:
            stat_info = item.stat()
            result_items.append(
                {
                    "name": item.name,
                    "path": str(item.absolute()),
                    "relative_path": str(item.relative_to(path)),
                    "type": "directory" if item.is_dir() else "file",
                    "size": stat_info.st_size if item.is_file() else None,
                    "modified_time": stat_info.st_mtime,
                }
            )

        return {
            "search_path": str(path.absolute()),
            "pattern": pattern,
            "total_matches": len(result_items),
            "files": len([item for item in result_items if item["type"] == "file"]),
            "directories": len(
                [item for item in result_items if item["type"] == "directory"]
            ),
            "matches": result_items,
        }


class DiskUsageTool(BaseTool):
    """Tool for getting disk usage information."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="path",
                type=str,
                description="Path to check disk usage for (default: current directory)",
                required=False,
            ),
            ToolParameter(
                name="human_readable",
                type=bool,
                description="Return sizes in human readable format (default: True)",
                required=False,
            ),
        ]

        super().__init__(
            name="disk_usage",
            description="Get disk usage information for a path",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        path_str = kwargs.get("path", ".")
        human_readable = kwargs.get("human_readable", True)

        path = Path(path_str)

        if not path.exists():
            raise FileNotFoundError(f"Path not found: {path_str}")

        def format_bytes(bytes_value):
            if not human_readable:
                return bytes_value

            for unit in ["B", "KB", "MB", "GB", "TB"]:
                if bytes_value < 1024.0:
                    return f"{bytes_value:.1f} {unit}"
                bytes_value /= 1024.0
            return f"{bytes_value:.1f} PB"

        if path.is_file():
            size = path.stat().st_size
            return {
                "path": str(path.absolute()),
                "type": "file",
                "size": format_bytes(size),
                "size_bytes": size,
            }

        elif path.is_dir():
            total_size = 0
            file_count = 0
            dir_count = 0

            for item in path.rglob("*"):
                if item.is_file():
                    total_size += item.stat().st_size
                    file_count += 1
                elif item.is_dir():
                    dir_count += 1

            # Get filesystem usage for the directory
            statvfs = os.statvfs(path)
            total_space = statvfs.f_frsize * statvfs.f_blocks
            # Use f_bavail if f_available is not available (compatibility across systems)
            free_space = statvfs.f_frsize * getattr(
                statvfs, "f_available", statvfs.f_bavail
            )
            used_space = total_space - free_space

            return {
                "path": str(path.absolute()),
                "type": "directory",
                "directory_size": format_bytes(total_size),
                "directory_size_bytes": total_size,
                "file_count": file_count,
                "directory_count": dir_count,
                "filesystem": {
                    "total_space": format_bytes(total_space),
                    "used_space": format_bytes(used_space),
                    "free_space": format_bytes(free_space),
                    "total_space_bytes": total_space,
                    "used_space_bytes": used_space,
                    "free_space_bytes": free_space,
                },
            }

        else:
            raise ValueError(f"Path is neither a file nor directory: {path_str}")
