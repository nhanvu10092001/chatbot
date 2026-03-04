"""Temporary file and directory operation tools for MCP IO package."""

import tempfile
from pathlib import Path
from typing import Any, Dict

from llm_utils_mcp import BaseTool, ToolParameter


class TemporaryFileTool(BaseTool):
    """Tool for creating temporary files."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="content",
                type=str,
                description="Content to write to the temporary file",
                required=False,
            ),
            ToolParameter(
                name="suffix",
                type=str,
                description="File suffix/extension (e.g., '.txt', '.json')",
                required=False,
            ),
            ToolParameter(
                name="prefix", type=str, description="File prefix", required=False
            ),
            ToolParameter(
                name="directory",
                type=str,
                description="Directory to create the temporary file in",
                required=False,
            ),
            ToolParameter(
                name="delete_on_close",
                type=bool,
                description="Delete file when closed (default: False)",
                required=False,
            ),
            ToolParameter(
                name="encoding",
                type=str,
                description="File encoding (default: utf-8)",
                required=False,
            ),
        ]

        super().__init__(
            name="temporary_file",
            description="Create a temporary file",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        content = kwargs.get("content")
        suffix = kwargs.get("suffix")
        prefix = kwargs.get("prefix")
        directory = kwargs.get("directory")
        delete_on_close = kwargs.get("delete_on_close", False)
        encoding = kwargs.get("encoding", "utf-8")

        # Create temporary file
        temp_file = tempfile.NamedTemporaryFile(
            mode="w+",
            suffix=suffix,
            prefix=prefix,
            dir=directory,
            delete=delete_on_close,
            encoding=encoding,
        )

        file_path = temp_file.name

        # Write content if provided
        bytes_written = 0
        if content is not None:
            temp_file.write(content)
            temp_file.flush()
            bytes_written = len(content.encode(encoding))

        # Close the file but keep it on disk if delete_on_close is False
        if not delete_on_close:
            temp_file.close()

        path = Path(file_path)
        file_size = path.stat().st_size if path.exists() else 0

        return {
            "file_path": file_path,
            "absolute_path": str(path.absolute()),
            "directory": str(path.parent.absolute()),
            "filename": path.name,
            "suffix": suffix or "",
            "prefix": prefix or "",
            "content_written": content is not None,
            "bytes_written": bytes_written,
            "file_size": file_size,
            "delete_on_close": delete_on_close,
            "encoding": encoding,
            "exists": path.exists(),
        }


class TemporaryDirectoryTool(BaseTool):
    """Tool for creating temporary directories."""

    def __init__(self):
        parameters = [
            ToolParameter(
                name="suffix", type=str, description="Directory suffix", required=False
            ),
            ToolParameter(
                name="prefix", type=str, description="Directory prefix", required=False
            ),
            ToolParameter(
                name="parent_directory",
                type=str,
                description="Parent directory to create the temporary directory in",
                required=False,
            ),
            ToolParameter(
                name="create_files",
                type=list,
                description="List of files to create in the temporary directory",
                required=False,
            ),
        ]

        super().__init__(
            name="temporary_directory",
            description="Create a temporary directory",
            parameters=parameters,
        )

    async def execute(self, **kwargs) -> Dict[str, Any]:
        suffix = kwargs.get("suffix")
        prefix = kwargs.get("prefix")
        parent_directory = kwargs.get("parent_directory")
        create_files = kwargs.get("create_files", [])

        # Create temporary directory
        temp_dir = tempfile.mkdtemp(suffix=suffix, prefix=prefix, dir=parent_directory)

        path = Path(temp_dir)
        created_files = []

        # Create files if specified
        if create_files:
            for file_info in create_files:
                if isinstance(file_info, str):
                    # Just filename
                    file_path = path / file_info
                    file_path.touch()
                    created_files.append(
                        {
                            "name": file_info,
                            "path": str(file_path.absolute()),
                            "content": None,
                            "size": 0,
                        }
                    )
                elif isinstance(file_info, dict):
                    # File with content
                    filename = file_info.get("name")
                    content = file_info.get("content", "")
                    encoding = file_info.get("encoding", "utf-8")

                    if not filename:
                        raise ValueError("File info must include 'name' field")

                    file_path = path / filename

                    # Create parent directories if needed
                    file_path.parent.mkdir(parents=True, exist_ok=True)

                    # Write content
                    with open(file_path, "w", encoding=encoding) as f:
                        f.write(content)

                    file_size = file_path.stat().st_size
                    created_files.append(
                        {
                            "name": filename,
                            "path": str(file_path.absolute()),
                            "content": content,
                            "size": file_size,
                            "encoding": encoding,
                        }
                    )
                else:
                    raise ValueError(f"Invalid file info type: {type(file_info)}")

        return {
            "directory_path": temp_dir,
            "absolute_path": str(path.absolute()),
            "parent_directory": str(path.parent.absolute()),
            "directory_name": path.name,
            "suffix": suffix or "",
            "prefix": prefix or "",
            "files_created": len(created_files),
            "created_files": created_files,
            "exists": path.exists(),
            "is_directory": path.is_dir(),
        }
