"""File operation tools for MCP IO package."""

import os
import shutil
from pathlib import Path
from typing import Any, Dict

import aiofiles
from llm_utils_mcp import BaseTool, ToolParameter

from ..logger import logger


class FileReadTool(BaseTool):
    """Tool for reading file contents."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path",
                type=str,
                description="Path to the file to read",
                required=True,
            ),
            ToolParameter(
                name="encoding",
                type=str,
                description="File encoding (default: utf-8)",
                default="utf-8",
                required=False,
            ),
            ToolParameter(
                name="max_size",
                type=int,
                description="Maximum file size to read in bytes (default: 10MB)",
                default=10 * 1024 * 1024,  # 10MB
                required=False,
            ),
        ]

        super().__init__(
            name="file_read",
            description="Read contents of a file",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]
        encoding = kwargs.get("encoding", "utf-8")
        max_size = kwargs.get("max_size", 10 * 1024 * 1024)  # 10MB default

        logger.info(f"Reading file: {file_path}")
        path = Path(file_path)

        if not path.exists():
            logger.error(f"File not found: {file_path}")
            raise FileNotFoundError(f"File not found: {file_path}")

        if not path.is_file():
            logger.error(f"Path is not a file: {file_path}")
            raise ValueError(f"Path is not a file: {file_path}")

        file_size = path.stat().st_size
        if file_size > max_size:
            logger.warning(f"File too large: {file_size} bytes (max: {max_size})")
            raise ValueError(f"File too large: {file_size} bytes (max: {max_size})")

        try:
            async with aiofiles.open(file_path, "r", encoding=encoding) as f:
                content = await f.read()

            logger.info(f"Successfully read file: {file_path} ({file_size} bytes)")
            return {
                "content": content,
                "file_path": str(path.absolute()),
                "size": file_size,
                "encoding": encoding,
            }
        except UnicodeDecodeError as e:
            logger.error(f"Failed to decode file with encoding {encoding}: {e}")
            raise ValueError(f"Failed to decode file with encoding {encoding}: {e}")


class FileWriteTool(BaseTool):
    """Tool for writing content to a file."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path",
                type=str,
                description="Path to the file to write",
                required=True,
            ),
            ToolParameter(
                name="content",
                type=str,
                description="Content to write to the file",
                required=True,
            ),
            ToolParameter(
                name="encoding",
                type=str,
                description="File encoding (default: utf-8)",
                required=False,
            ),
            ToolParameter(
                name="create_dirs",
                type=bool,
                description="Create parent directories if they don't exist (default: True)",
                required=False,
            ),
        ]

        super().__init__(
            name="file_write",
            description="Write content to a file",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]
        content = kwargs["content"]
        encoding = kwargs.get("encoding", "utf-8")
        create_dirs = kwargs.get("create_dirs", True)

        logger.info(f"Writing to file: {file_path}")
        path = Path(file_path)

        if create_dirs:
            logger.info(f"Creating parent directories for: {file_path}")
            path.parent.mkdir(parents=True, exist_ok=True)

        async with aiofiles.open(file_path, "w", encoding=encoding) as f:
            await f.write(content)

        file_size = path.stat().st_size
        logger.info(f"Successfully wrote to file: {file_path} ({file_size} bytes)")

        return {
            "file_path": str(path.absolute()),
            "bytes_written": len(content.encode(encoding)),
            "size": file_size,
            "encoding": encoding,
        }


class FileAppendTool(BaseTool):
    """Tool for appending content to a file."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path",
                type=str,
                description="Path to the file to append to",
                required=True,
            ),
            ToolParameter(
                name="content",
                type=str,
                description="Content to append to the file",
                required=True,
            ),
            ToolParameter(
                name="encoding",
                type=str,
                description="File encoding (default: utf-8)",
                required=False,
            ),
            ToolParameter(
                name="create_dirs",
                type=bool,
                description="Create parent directories if they don't exist (default: True)",
                required=False,
            ),
        ]

        super().__init__(
            name="file_append",
            description="Append content to a file",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]
        content = kwargs["content"]
        encoding = kwargs.get("encoding", "utf-8")
        create_dirs = kwargs.get("create_dirs", True)

        path = Path(file_path)

        if create_dirs:
            path.parent.mkdir(parents=True, exist_ok=True)

        original_size = path.stat().st_size if path.exists() else 0

        async with aiofiles.open(file_path, "a", encoding=encoding) as f:
            await f.write(content)

        new_size = path.stat().st_size

        return {
            "file_path": str(path.absolute()),
            "bytes_appended": len(content.encode(encoding)),
            "original_size": original_size,
            "new_size": new_size,
            "encoding": encoding,
        }


class FileDeleteTool(BaseTool):
    """Tool for deleting a file."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path",
                type=str,
                description="Path to the file to delete",
                required=True,
            ),
            ToolParameter(
                name="missing_ok",
                type=bool,
                description="Don't raise error if file doesn't exist (default: False)",
                required=False,
            ),
        ]

        super().__init__(
            name="file_delete", description="Delete a file", parameters=parameters
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]
        missing_ok = kwargs.get("missing_ok", False)

        path = Path(file_path)

        if not path.exists():
            if missing_ok:
                return {
                    "file_path": str(path.absolute()),
                    "deleted": False,
                    "reason": "File did not exist",
                }
            else:
                raise FileNotFoundError(f"File not found: {file_path}")

        if not path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")

        file_size = path.stat().st_size
        path.unlink()

        return {"file_path": str(path.absolute()), "deleted": True, "size": file_size}


class FileCopyTool(BaseTool):
    """Tool for copying a file."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="source_path",
                type=str,
                description="Path to the source file",
                required=True,
            ),
            ToolParameter(
                name="destination_path",
                type=str,
                description="Path to the destination file",
                required=True,
            ),
            ToolParameter(
                name="create_dirs",
                type=bool,
                description="Create parent directories if they don't exist (default: True)",
                required=False,
            ),
            ToolParameter(
                name="overwrite",
                type=bool,
                description="Overwrite destination if it exists (default: False)",
                required=False,
            ),
        ]

        super().__init__(
            name="file_copy",
            description="Copy a file to another location",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        source_path = kwargs["source_path"]
        destination_path = kwargs["destination_path"]
        create_dirs = kwargs.get("create_dirs", True)
        overwrite = kwargs.get("overwrite", False)

        source = Path(source_path)
        destination = Path(destination_path)

        if not source.exists():
            raise FileNotFoundError(f"Source file not found: {source_path}")

        if not source.is_file():
            raise ValueError(f"Source path is not a file: {source_path}")

        if destination.exists() and not overwrite:
            raise FileExistsError(f"Destination file exists: {destination_path}")

        if create_dirs:
            destination.parent.mkdir(parents=True, exist_ok=True)

        shutil.copy2(source, destination)

        return {
            "source_path": str(source.absolute()),
            "destination_path": str(destination.absolute()),
            "size": destination.stat().st_size,
        }


class FileMoveTool(BaseTool):
    """Tool for moving/renaming a file."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="source_path",
                type=str,
                description="Path to the source file",
                required=True,
            ),
            ToolParameter(
                name="destination_path",
                type=str,
                description="Path to the destination file",
                required=True,
            ),
            ToolParameter(
                name="create_dirs",
                type=bool,
                description="Create parent directories if they don't exist (default: True)",
                required=False,
            ),
            ToolParameter(
                name="overwrite",
                type=bool,
                description="Overwrite destination if it exists (default: False)",
                required=False,
            ),
        ]

        super().__init__(
            name="file_move", description="Move or rename a file", parameters=parameters
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        source_path = kwargs["source_path"]
        destination_path = kwargs["destination_path"]
        create_dirs = kwargs.get("create_dirs", True)
        overwrite = kwargs.get("overwrite", False)

        source = Path(source_path)
        destination = Path(destination_path)

        if not source.exists():
            raise FileNotFoundError(f"Source file not found: {source_path}")

        if not source.is_file():
            raise ValueError(f"Source path is not a file: {source_path}")

        if destination.exists() and not overwrite:
            raise FileExistsError(f"Destination file exists: {destination_path}")

        if create_dirs:
            destination.parent.mkdir(parents=True, exist_ok=True)

        source_size = source.stat().st_size
        shutil.move(source, destination)

        return {
            "source_path": str(Path(source_path).absolute()),
            "destination_path": str(destination.absolute()),
            "size": source_size,
        }


class FileExistsTool(BaseTool):
    """Tool for checking if a file exists."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path", type=str, description="Path to check", required=True
            )
        ]

        super().__init__(
            name="file_exists",
            description="Check if a file exists",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]
        path = Path(file_path)

        return {
            "file_path": str(path.absolute()),
            "exists": path.exists(),
            "is_file": path.is_file() if path.exists() else False,
            "is_directory": path.is_dir() if path.exists() else False,
        }


class FileInfoTool(BaseTool):
    """Tool for getting file information."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path",
                type=str,
                description="Path to the file",
                required=True,
            )
        ]

        super().__init__(
            name="file_info",
            description="Get detailed information about a file",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        stat_info = path.stat()

        return {
            "file_path": str(path.absolute()),
            "name": path.name,
            "parent": str(path.parent.absolute()),
            "size": stat_info.st_size,
            "is_file": path.is_file(),
            "is_directory": path.is_dir(),
            "is_symlink": path.is_symlink(),
            "created_time": stat_info.st_ctime,
            "modified_time": stat_info.st_mtime,
            "accessed_time": stat_info.st_atime,
            "permissions": oct(stat_info.st_mode)[-3:],
            "owner_uid": stat_info.st_uid,
            "group_gid": stat_info.st_gid,
        }


class FilePermissionsTool(BaseTool):
    """Tool for managing file permissions."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="file_path",
                type=str,
                description="Path to the file",
                required=True,
            ),
            ToolParameter(
                name="permissions",
                type=str,
                description="Permissions in octal format (e.g., '755', '644')",
                required=False,
            ),
            ToolParameter(
                name="action",
                type=str,
                description="Action: 'get' to read permissions, 'set' to change permissions",
                required=True,
            ),
        ]

        super().__init__(
            name="file_permissions",
            description="Get or set file permissions",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        file_path = kwargs["file_path"]
        permissions = kwargs.get("permissions")
        action = kwargs["action"]

        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        if action == "get":
            stat_info = path.stat()
            current_permissions = oct(stat_info.st_mode)[-3:]

            return {
                "file_path": str(path.absolute()),
                "permissions": current_permissions,
                "readable": os.access(path, os.R_OK),
                "writable": os.access(path, os.W_OK),
                "executable": os.access(path, os.X_OK),
            }

        elif action == "set":
            if not permissions:
                raise ValueError("Permissions parameter required for 'set' action")

            try:
                # Convert octal string to integer
                perm_int = int(permissions, 8)
                path.chmod(perm_int)

                return {
                    "file_path": str(path.absolute()),
                    "old_permissions": oct(path.stat().st_mode)[-3:],
                    "new_permissions": permissions,
                    "success": True,
                }
            except ValueError:
                raise ValueError(
                    f"Invalid permissions format: {permissions}. Use octal format like '755'"
                )

        else:
            raise ValueError(f"Invalid action: {action}. Use 'get' or 'set'")
