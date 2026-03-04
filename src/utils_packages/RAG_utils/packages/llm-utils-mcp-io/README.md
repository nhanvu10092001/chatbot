# LLM Utils MCP IO

IO tools package for MCP (Model Context Protocol) providing comprehensive file system and data I/O operations. This package extends the llm-utils-mcp framework with specialized tools for file and directory management.

## Features

- **Comprehensive File Operations**: Read, write, append, delete, copy, move files
- **Directory Management**: List, create, delete directories with recursive options
- **Path Utilities**: Join, split, and manipulate file paths
- **Temporary Resources**: Create temporary files and directories
- **File Information**: Get detailed file/directory metadata and permissions
- **Search Capabilities**: Find files by patterns with flexible filtering
- **Disk Usage**: Monitor disk space and directory sizes
- **Async Support**: All operations are async-compatible
- **Error Handling**: Clear, actionable error messages
- **MCP Integration**: Seamlessly integrates with llm-utils-mcp server framework

## Installation

```bash
# Basic installation
pip install llm-utils-mcp-io

# With enhanced file operations
pip install llm-utils-mcp-io[enhanced]

# With data processing capabilities
pip install llm-utils-mcp-io[data]

# With archive operations
pip install llm-utils-mcp-io[archive]

# Full installation with all features
pip install llm-utils-mcp-io[full]

# Development installation
pip install llm-utils-mcp-io[dev]
```

## Quick Start

### 1. Using Individual Tools

```python
from llm_utils_mcp_io import FileReadTool, FileWriteTool, DirectoryListTool

# Read a file
file_reader = FileReadTool()
result = await file_reader.execute(file_path="example.txt")
print(result["content"])

# Write to a file
file_writer = FileWriteTool()
await file_writer.execute(
    file_path="output.txt",
    content="Hello, World!",
    create_dirs=True
)

# List directory contents
dir_lister = DirectoryListTool()
result = await dir_lister.execute(
    directory_path="/path/to/directory",
    recursive=True,
    include_hidden=False
)
print(f"Found {result['total_items']} items")
```

### 2. Using with MCP Server

```python
from llm_utils_mcp import MCPServer, ServerConfig
from llm_utils_mcp_io import *

# Create server
config = ServerConfig(
    name="io_server",
    description="File I/O Operations Server",
    version="1.0.0"
)
server = MCPServer(config)

# Add IO tools
io_tools = [
    FileReadTool(),
    FileWriteTool(),
    DirectoryListTool(),
    DirectoryCreateTool(),
    FileCopyTool(),
    FindFilesTool(),
    DiskUsageTool()
]

for tool in io_tools:
    await server.add_tool(tool)

# Export as FastMCP server
fastmcp_server = server.export_fastmcp()
```

### 3. Using the Plugin System

```python
from llm_utils_core import load_plugins

# Load the IO tools plugin
plugins = load_plugins()
io_plugin = plugins["mcp_io_tools"]

# Configure and run
context = {
    "server_name": "my_io_server",
    "tools": "all",  # or specify specific tool names
    "port": 8001
}
result = await io_plugin.run(context)
print(f"Server started with {len(result['tools_added'])} tools")
```

## Available Tools

### File Operations

#### FileReadTool
Read contents of a file with encoding support and size limits.

```python
result = await FileReadTool().execute(
    file_path="document.txt",
    encoding="utf-8",
    max_size=1024*1024  # 1MB limit
)
```

#### FileWriteTool
Write content to a file with directory creation.

```python
await FileWriteTool().execute(
    file_path="output/data.txt",
    content="File content",
    create_dirs=True,
    encoding="utf-8"
)
```

#### FileAppendTool
Append content to an existing file.

```python
await FileAppendTool().execute(
    file_path="log.txt",
    content="New log entry\n",
    create_dirs=True
)
```

#### FileDeleteTool
Delete files with optional error handling.

```python
await FileDeleteTool().execute(
    file_path="temp.txt",
    missing_ok=True
)
```

#### FileCopyTool
Copy files to new locations.

```python
await FileCopyTool().execute(
    source_path="source.txt",
    destination_path="backup/source.txt",
    create_dirs=True,
    overwrite=False
)
```

#### FileMoveTool
Move or rename files.

```python
await FileMoveTool().execute(
    source_path="old_name.txt",
    destination_path="new_name.txt",
    overwrite=False
)
```

#### FileExistsTool
Check if files or directories exist.

```python
result = await FileExistsTool().execute(file_path="check.txt")
print(f"Exists: {result['exists']}, Is file: {result['is_file']}")
```

#### FileInfoTool
Get detailed file information.

```python
result = await FileInfoTool().execute(file_path="document.pdf")
print(f"Size: {result['size']}, Modified: {result['modified_time']}")
```

#### FilePermissionsTool
Get or set file permissions.

```python
# Get permissions
result = await FilePermissionsTool().execute(
    file_path="script.sh",
    action="get"
)

# Set permissions
await FilePermissionsTool().execute(
    file_path="script.sh",
    action="set",
    permissions="755"
)
```

### Directory Operations

#### DirectoryListTool
List directory contents with filtering options.

```python
result = await DirectoryListTool().execute(
    directory_path="/home/user",
    recursive=True,
    include_hidden=False,
    file_types_only="files"  # "files", "directories", or "all"
)
```

#### DirectoryCreateTool
Create directories with parent creation.

```python
await DirectoryCreateTool().execute(
    directory_path="/path/to/new/directory",
    parents=True,
    exist_ok=True
)
```

#### DirectoryDeleteTool
Delete directories with recursive option.

```python
await DirectoryDeleteTool().execute(
    directory_path="/path/to/directory",
    recursive=True,
    missing_ok=False
)
```

#### WorkingDirectoryTool
Get the current working directory.

```python
result = await WorkingDirectoryTool().execute()
print(f"Current directory: {result['working_directory']}")
```

#### ChangeDirectoryTool
Change the current working directory.

```python
result = await ChangeDirectoryTool().execute(
    directory_path="/new/working/directory"
)
```

#### FindFilesTool
Find files and directories by pattern.

```python
result = await FindFilesTool().execute(
    search_path="/home/user",
    pattern="*.py",
    case_sensitive=False,
    file_types_only="files",
    max_results=50
)
```

#### DiskUsageTool
Get disk usage information.

```python
result = await DiskUsageTool().execute(
    path="/home/user/documents",
    human_readable=True
)
print(f"Directory size: {result['directory_size']}")
print(f"Free space: {result['filesystem']['free_space']}")
```

### Path Operations

#### PathJoinTool
Join path components safely.

```python
result = await PathJoinTool().execute(
    base_path="/home/user",
    path_components=["documents", "projects", "file.txt"],
    normalize=True
)
```

#### PathSplitTool
Split paths into components.

```python
result = await PathSplitTool().execute(
    file_path="/home/user/documents/file.txt"
)
print(f"Parts: {result['parts']}")
print(f"Parent: {result['parent']}")
print(f"Name: {result['name']}")
print(f"Stem: {result['stem']}")
print(f"Suffix: {result['suffix']}")
```

### Temporary Operations

#### TemporaryFileTool
Create temporary files.

```python
result = await TemporaryFileTool().execute(
    content="Temporary content",
    suffix=".txt",
    prefix="temp_",
    delete_on_close=False
)
print(f"Temporary file: {result['file_path']}")
```

#### TemporaryDirectoryTool
Create temporary directories with optional files.

```python
result = await TemporaryDirectoryTool().execute(
    prefix="temp_dir_",
    create_files=[
        "readme.txt",
        {
            "name": "config.json",
            "content": '{"setting": "value"}',
            "encoding": "utf-8"
        }
    ]
)
```

## Error Handling

All tools provide clear, actionable error messages:

```python
try:
    await FileReadTool().execute(file_path="nonexistent.txt")
except FileNotFoundError as e:
    print(f"File error: {e}")

try:
    await DirectoryCreateTool().execute(
        directory_path="/root/restricted",
        parents=False
    )
except PermissionError as e:
    print(f"Permission error: {e}")
```

## Integration Examples

### File Processing Pipeline

```python
from llm_utils_mcp_io import *

async def process_files(input_dir: str, output_dir: str):
    # Find all text files
    finder = FindFilesTool()
    files = await finder.execute(
        search_path=input_dir,
        pattern="*.txt",
        file_types_only="files"
    )
    
    # Create output directory
    dir_creator = DirectoryCreateTool()
    await dir_creator.execute(
        directory_path=output_dir,
        parents=True
    )
    
    # Process each file
    reader = FileReadTool()
    writer = FileWriteTool()
    
    for file_info in files["matches"]:
        # Read file
        content = await reader.execute(file_path=file_info["path"])
        
        # Process content (example: uppercase)
        processed = content["content"].upper()
        
        # Write to output directory
        output_path = f"{output_dir}/processed_{file_info['name']}"
        await writer.execute(
            file_path=output_path,
            content=processed
        )
    
    print(f"Processed {len(files['matches'])} files")
```

### Backup System

```python
async def backup_directory(source_dir: str, backup_dir: str):
    # Get directory info
    disk_usage = DiskUsageTool()
    usage_info = await disk_usage.execute(path=source_dir)
    
    print(f"Backing up {usage_info['directory_size']} of data...")
    
    # Create backup directory with timestamp
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{backup_dir}/backup_{timestamp}"
    
    dir_creator = DirectoryCreateTool()
    await dir_creator.execute(directory_path=backup_path, parents=True)
    
    # Find all files to backup
    finder = FindFilesTool()
    files = await finder.execute(
        search_path=source_dir,
        pattern="**/*",
        file_types_only="files"
    )
    
    # Copy files
    copier = FileCopyTool()
    for file_info in files["matches"]:
        relative_path = file_info["relative_path"]
        dest_path = f"{backup_path}/{relative_path}"
        
        await copier.execute(
            source_path=file_info["path"],
            destination_path=dest_path,
            create_dirs=True
        )
    
    print(f"Backup completed: {backup_path}")
```

## Development

```bash
# Install development dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run linting
black .
isort .
mypy .
```

## License

This project is licensed under the MIT License.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

