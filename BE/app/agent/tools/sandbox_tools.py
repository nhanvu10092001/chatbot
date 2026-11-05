"""Sandboxed Filesystem (`ls`, `read_file`, `write_file`, `edit_file`) and Python Code Execution (`execute_python`) tools.

Provides an isolated per-user sandbox directory on disk with:
1. Strict path-traversal and symlink jail enforcement (`_resolve_sandbox_path`).
2. Bidirectional synchronization with LangGraph `DeepAgentState["files"]` so `deepagents`
   built-in tools (`ls`, `read_file`, `write_file`, `edit_file`) operate inside the physical
   sandbox directory while preserving `DeepAgentState` compatibility.
3. Isolated Python code execution (`execute_python`) running in a sanitized subprocess
   jailed to the same sandbox directory via `sys.addaudithook`, environment scrubbing,
   AST validation, and wall-clock timeouts.
"""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import os
from pathlib import PurePosixPath, PureWindowsPath, Path
import re
import subprocess
import sys
import tempfile
import textwrap
import time
from typing import Annotated, Any, Dict, List, Optional, Union

from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolCallId, StructuredTool, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command
from pydantic import BaseModel, Field

from deepagents.prompts import EDIT_DESCRIPTION, TOOL_DESCRIPTION
from deepagents.state import DeepAgentState

logger = logging.getLogger("BE.agent.tools.sandbox")

MAX_SANDBOX_FILE_BYTES = 2 * 1024 * 1024  # 2 MB per file
MAX_SANDBOX_OUTPUT_CHARS = 16000
DEFAULT_TIMEOUT_SECONDS = 15
MAX_TIMEOUT_SECONDS = 30

# Host system directories that must never be accessed even if passed as an absolute path
_FORBIDDEN_HOST_PREFIXES = (
    "/etc",
    "/var",
    "/usr",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/root",
    "/home",
    "/Users",
    "/proc",
    "/sys",
    "/dev",
    "/opt",
    "/private",
    "/Library",
    "/System",
    "/Applications",
    "/Volumes",
    "/boot",
    "/run",
    "/srv",
    "/mnt",
)

# Blocked modules in sandbox Python execution to prevent host/network/process escape
_BLOCKED_PYTHON_MODULES = frozenset(
    {
        "subprocess",
        "pty",
        "tty",
        "termios",
        "fcntl",
        "resource",
        "grp",
        "pwd",
        "spwd",
        "crypt",
        "ctypes",
        "_ctypes",
        "multiprocessing",
        "concurrent",
        "socket",
        "ssl",
        "http",
        "urllib",
        " urllib3",
        "requests",
        "httpx",
        "aiohttp",
        "websockets",
        "ftplib",
        "poplib",
        "imaplib",
        "smtplib",
        "telnetlib",
        "xmlrpc",
        "webbrowser",
        "tkinter",
        "turtle",
        " importlib",
        "inspect",
        "gc",
        "builtins",
        "__builtin__",
    }
)

_BLOCKED_OS_ATTRS = frozenset(
    {
        "system",
        "popen",
        "spawnl",
        "spawnle",
        "spawnlp",
        "spawnlpe",
        "spawnv",
        "spawnve",
        "spawnvp",
        "spawnvpe",
        "posix_spawn",
        "posix_spawnp",
        "execl",
        "execle",
        "execlp",
        "execlpe",
        "execv",
        "execve",
        "execvp",
        "execvpe",
        "fork",
        "forkpty",
        "kill",
        "killpg",
        "plock",
        "putenv",
        "unsetenv",
        "chdir",
        "fchdir",
        "chroot",
        "chown",
        "fchown",
        "lchown",
        "chmod",
        "fchmod",
        "setuid",
        "seteuid",
        "setreuid",
        "setgid",
        "setegid",
        "setregid",
        "setgroups",
        "setsid",
        "setpgid",
        "setpgrp",
        "open",
        "openpty",
        "pipe",
        "dup",
        "dup2",
        "link",
        "symlink",
    }
)


def get_sandbox_base_dir() -> Path:
    """Return the root directory on the host where isolated user sandboxes are stored."""
    custom_root = os.getenv("AGENT_SANDBOX_ROOT", "").strip()
    if custom_root:
        base = Path(custom_root).expanduser().resolve()
    else:
        base = (Path(tempfile.gettempdir()) / "claude_agent_sandbox").resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base


def _extract_sandbox_namespace(
    config: Optional[RunnableConfig] = None,
    state: Optional[Dict[str, Any]] = None,
) -> str:
    """Determine the isolated sandbox namespace (`user_id` or `session_id`) for the current turn."""
    if config and isinstance(config, dict):
        cfg = config.get("configurable") or {}
        if isinstance(cfg, dict):
            uid = cfg.get("user_id")
            if uid and str(uid).strip():
                safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(uid).strip())[:64]
                if safe:
                    return f"user_{safe}"
            sid = cfg.get("session_id") or cfg.get("thread_id")
            if sid and str(sid).strip():
                safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(sid).strip())[:64]
                if safe:
                    return f"session_{safe}"
    return "default_workspace"


def get_user_sandbox_dir(
    config: Optional[RunnableConfig] = None,
    state: Optional[Dict[str, Any]] = None,
) -> Path:
    """Return (and create if needed) the isolated sandbox directory for the current user/session."""
    base = get_sandbox_base_dir()
    namespace = _extract_sandbox_namespace(config=config, state=state)
    sandbox_dir = (base / namespace).resolve()
    if not sandbox_dir.is_relative_to(base):
        raise PermissionError("Sandbox security violation: Invalid sandbox namespace.")
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(sandbox_dir, 0o700)
    except OSError:
        pass
    return sandbox_dir


def _resolve_sandbox_path(file_path: str, sandbox_dir: Path) -> tuple[Path, str]:
    """Resolve `file_path` strictly inside `sandbox_dir`.

    Returns `(resolved_absolute_path, normalized_relative_posix_path)`.
    Raises `PermissionError` if `file_path` attempts path traversal (`..`),
    targets a forbidden host directory, or resolves outside `sandbox_dir`.
    """
    raw = (file_path or "").strip()
    if not raw:
        raise ValueError("File path cannot be empty.")
    if "\x00" in raw:
        raise PermissionError("Sandbox security violation: Null byte in file path.")

    normalized_slashes = raw.replace("\\", "/")

    # 1. Reject any '..' traversal segments immediately
    posix_parts = PurePosixPath(normalized_slashes).parts
    win_parts = PureWindowsPath(raw).parts
    if ".." in posix_parts or ".." in win_parts:
        raise PermissionError(
            f"Sandbox security violation: Path traversal ('..') is not allowed in '{file_path}'."
        )

    sandbox_root = sandbox_dir.resolve()

    # 2. If the caller passed the exact sandbox_root prefix, strip it cleanly
    sandbox_root_str = str(sandbox_root).replace("\\", "/")
    if normalized_slashes.startswith(sandbox_root_str + "/"):
        normalized_slashes = normalized_slashes[len(sandbox_root_str) + 1 :]
    elif normalized_slashes == sandbox_root_str:
        raise ValueError("File path must point to a file inside the sandbox, not the root directory.")

    # 3. Block known host system paths when given as absolute paths
    if normalized_slashes.startswith("/"):
        for prefix in _FORBIDDEN_HOST_PREFIXES:
            if normalized_slashes == prefix or normalized_slashes.startswith(prefix + "/"):
                raise PermissionError(
                    f"Sandbox security violation: Access to host path '{file_path}' outside sandbox is prohibited."
                )

    # 4. Strip virtual workspace prefixes (`/workspace/`, `/sandbox/`, leading `/`, `./`)
    rel_str = normalized_slashes.lstrip("/")
    for virtual_prefix in ("workspace/", "sandbox/"):
        if rel_str.startswith(virtual_prefix):
            rel_str = rel_str[len(virtual_prefix) :]
    while rel_str.startswith("./"):
        rel_str = rel_str[2:]
    rel_str = rel_str.strip("/")

    if not rel_str or rel_str == ".":
        raise ValueError(f"Invalid file path '{file_path}'. Provide a file name inside the sandbox.")

    candidate = sandbox_root / rel_str
    # Check symlink escape before and after resolving
    if candidate.is_symlink():
        raise PermissionError("Sandbox security violation: Symbolic links are not permitted in sandbox.")

    resolved = candidate.resolve()
    if not resolved.is_relative_to(sandbox_root):
        raise PermissionError(
            f"Sandbox security violation: Path '{file_path}' escapes sandbox boundary."
        )
    if resolved == sandbox_root:
        raise ValueError(f"Invalid file path '{file_path}'. Must specify a file name.")

    # Walk parent directories to ensure no intermediate symlink points outside sandbox
    curr = resolved.parent
    while curr != sandbox_root and curr.is_relative_to(sandbox_root):
        if curr.is_symlink():
            raise PermissionError("Sandbox security violation: Symbolic link parent directory detected.")
        curr = curr.parent

    rel_posix = resolved.relative_to(sandbox_root).as_posix()
    return resolved, rel_posix


def _sync_state_files_to_sandbox(
    state: Optional[Dict[str, Any]],
    sandbox_dir: Path,
) -> Dict[str, str]:
    """Materialize any in-memory `state['files']` entries onto `sandbox_dir` if not yet written,
    and load all existing files from `sandbox_dir` back into a unified dict.
    """
    state_files: Dict[str, str] = {}
    if isinstance(state, dict) and isinstance(state.get("files"), dict):
        state_files = dict(state["files"])

    # Write in-memory state files to sandbox disk if missing on disk
    for raw_path, content in state_files.items():
        if not isinstance(content, str):
            continue
        try:
            disk_path, _ = _resolve_sandbox_path(raw_path, sandbox_dir)
            if not disk_path.exists():
                disk_path.parent.mkdir(parents=True, exist_ok=True)
                disk_path.write_text(content, encoding="utf-8")
        except Exception:
            continue

    # Read current sandbox directory files into dict
    synced: Dict[str, str] = {}
    for file_item in sorted(sandbox_dir.rglob("*")):
        if file_item.is_file() and not file_item.is_symlink():
            rel_name = file_item.relative_to(sandbox_dir).as_posix()
            if rel_name.startswith("_sandbox_runner") or rel_name.startswith("__pycache__/"):
                continue
            try:
                if file_item.stat().st_size <= MAX_SANDBOX_FILE_BYTES:
                    synced[rel_name] = file_item.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    return synced


def _list_sandbox_files(sandbox_dir: Path) -> List[str]:
    """Return sorted relative POSIX file paths in `sandbox_dir` (excluding internal runner artifacts)."""
    files: List[str] = []
    if not sandbox_dir.exists():
        return files
    for item in sorted(sandbox_dir.rglob("*")):
        if item.is_file() and not item.is_symlink():
            rel = item.relative_to(sandbox_dir).as_posix()
            if rel.startswith("_sandbox_runner") or "/__pycache__/" in f"/{rel}":
                continue
            files.append(rel)
    return files


# =====================================================================
# 1. Sandboxed DeepAgents Built-in Tools (`ls`, `read_file`, `write_file`, `edit_file`)
# =====================================================================


@tool
def sandbox_ls(
    state: Annotated[DeepAgentState, InjectedState] = None,
    config: RunnableConfig = None,
) -> list[str]:
    """List all files in the isolated sandbox workspace."""
    sandbox_dir = get_user_sandbox_dir(config=config, state=state)
    _sync_state_files_to_sandbox(state, sandbox_dir)
    return _list_sandbox_files(sandbox_dir)


sandbox_ls.name = "ls"


@tool(description=TOOL_DESCRIPTION)
def sandbox_read_file(
    file_path: str,
    state: Annotated[DeepAgentState, InjectedState] = None,
    offset: int = 0,
    limit: int = 2000,
    config: RunnableConfig = None,
) -> str:
    """Read a file from the isolated sandbox workspace."""
    try:
        sandbox_dir = get_user_sandbox_dir(config=config, state=state)
        _sync_state_files_to_sandbox(state, sandbox_dir)
        target_path, rel_path = _resolve_sandbox_path(file_path, sandbox_dir)
    except (PermissionError, ValueError) as exc:
        return f"Error: {exc}"

    if not target_path.exists() or not target_path.is_file():
        return f"Error: File '{file_path}' not found in sandbox"

    try:
        content = target_path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return f"Error reading file '{rel_path}': {exc}"

    if not content or content.strip() == "":
        return "System reminder: File exists but has empty contents"

    lines = content.splitlines()
    start_idx = max(0, int(offset))
    end_idx = min(start_idx + max(1, int(limit)), len(lines))

    if start_idx >= len(lines):
        return f"Error: Line offset {offset} exceeds file length ({len(lines)} lines)"

    result_lines = []
    for i in range(start_idx, end_idx):
        line_content = lines[i]
        if len(line_content) > 2000:
            line_content = line_content[:2000]
        line_number = i + 1
        result_lines.append(f"{line_number:6d}\t{line_content}")

    return "\n".join(result_lines)


sandbox_read_file.name = "read_file"


@tool
def sandbox_write_file(
    file_path: str,
    content: str,
    state: Annotated[DeepAgentState, InjectedState] = None,
    tool_call_id: Annotated[str, InjectedToolCallId] = None,
    config: RunnableConfig = None,
) -> Union[Command, str]:
    """Write content to a file inside the isolated sandbox workspace."""
    try:
        sandbox_dir = get_user_sandbox_dir(config=config, state=state)
        target_path, rel_path = _resolve_sandbox_path(file_path, sandbox_dir)
    except (PermissionError, ValueError) as exc:
        err_msg = f"Error: {exc}"
        if tool_call_id:
            return Command(update={"messages": [ToolMessage(err_msg, tool_call_id=tool_call_id)]})
        return err_msg

    encoded = (content or "").encode("utf-8", errors="replace")
    if len(encoded) > MAX_SANDBOX_FILE_BYTES:
        err_msg = f"Error: File size ({len(encoded)} bytes) exceeds sandbox limit ({MAX_SANDBOX_FILE_BYTES} bytes)."
        if tool_call_id:
            return Command(update={"messages": [ToolMessage(err_msg, tool_call_id=tool_call_id)]})
        return err_msg

    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(content or "", encoding="utf-8")
    except Exception as exc:
        err_msg = f"Error writing file '{rel_path}' in sandbox: {exc}"
        if tool_call_id:
            return Command(update={"messages": [ToolMessage(err_msg, tool_call_id=tool_call_id)]})
        return err_msg

    files = _sync_state_files_to_sandbox(state, sandbox_dir)
    files[rel_path] = content or ""
    msg_text = f"Updated file {rel_path}"

    if tool_call_id:
        return Command(
            update={
                "files": files,
                "messages": [ToolMessage(msg_text, tool_call_id=tool_call_id)],
            }
        )
    return msg_text


sandbox_write_file.name = "write_file"


@tool(description=EDIT_DESCRIPTION)
def sandbox_edit_file(
    file_path: str,
    old_string: str,
    new_string: str,
    state: Annotated[DeepAgentState, InjectedState] = None,
    tool_call_id: Annotated[str, InjectedToolCallId] = None,
    replace_all: bool = False,
    config: RunnableConfig = None,
) -> Union[Command, str]:
    """Perform exact string replacements in a file inside the isolated sandbox workspace."""
    try:
        sandbox_dir = get_user_sandbox_dir(config=config, state=state)
        _sync_state_files_to_sandbox(state, sandbox_dir)
        target_path, rel_path = _resolve_sandbox_path(file_path, sandbox_dir)
    except (PermissionError, ValueError) as exc:
        return f"Error: {exc}"

    if not target_path.exists() or not target_path.is_file():
        return f"Error: File '{file_path}' not found"

    try:
        content = target_path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return f"Error reading file '{rel_path}': {exc}"

    if old_string not in content:
        return f"Error: String not found in file: '{old_string}'"

    occurrences = content.count(old_string)
    if not replace_all and occurrences > 1:
        return (
            f"Error: String '{old_string}' appears {occurrences} times in file. "
            "Use replace_all=True to replace all instances, or provide a more specific string with surrounding context."
        )

    if replace_all:
        new_content = content.replace(old_string, new_string)
        result_msg = f"Successfully replaced {occurrences} instance(s) of the string in '{rel_path}'"
    else:
        new_content = content.replace(old_string, new_string, 1)
        result_msg = f"Successfully replaced string in '{rel_path}'"

    encoded = new_content.encode("utf-8", errors="replace")
    if len(encoded) > MAX_SANDBOX_FILE_BYTES:
        return f"Error: Edited file size exceeds sandbox limit ({MAX_SANDBOX_FILE_BYTES} bytes)."

    target_path.write_text(new_content, encoding="utf-8")
    files = _sync_state_files_to_sandbox(state, sandbox_dir)
    files[rel_path] = new_content

    if tool_call_id:
        return Command(
            update={
                "files": files,
                "messages": [ToolMessage(result_msg, tool_call_id=tool_call_id)],
            }
        )
    return result_msg


sandbox_edit_file.name = "edit_file"


# =====================================================================
# 2. Sandboxed Python Code Execution Tool (`execute_python`)
# =====================================================================


class ExecutePythonInput(BaseModel):
    """Input schema for executing Python code inside the isolated sandbox workspace."""

    code: Optional[str] = Field(
        default=None,
        description=(
            "Python source code to execute inside the isolated sandbox directory. "
            "Can read and write files in the sandbox created by `write_file` / `edit_file`."
        ),
    )
    file_path: Optional[str] = Field(
        default=None,
        description=(
            "Optional file name inside the sandbox (e.g. 'script.py'). "
            "If both `code` and `file_path` are provided, `code` is saved to `file_path` and executed. "
            "If only `file_path` is provided, executes that existing sandbox file."
        ),
    )
    timeout_seconds: int = Field(
        default=DEFAULT_TIMEOUT_SECONDS,
        ge=1,
        le=MAX_TIMEOUT_SECONDS,
        description="Maximum execution time in seconds (1 to 30, default 15).",
    )


def _validate_sandbox_python_ast(source_code: str) -> None:
    """Validate Python AST to reject host process/network/system escape imports and calls."""
    tree = ast.parse(source_code, mode="exec")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top_mod = alias.name.split(".")[0].strip()
                if top_mod in _BLOCKED_PYTHON_MODULES:
                    raise PermissionError(
                        f"Sandbox security violation: Importing module '{top_mod}' is disallowed in sandbox."
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                top_mod = node.module.split(".")[0].strip()
                if top_mod in _BLOCKED_PYTHON_MODULES:
                    raise PermissionError(
                        f"Sandbox security violation: Importing from module '{top_mod}' is disallowed in sandbox."
                    )
        elif isinstance(node, ast.Attribute):
            if node.attr in (
                "__subclasses__",
                "__globals__",
                "__builtins__",
                "__code__",
                "__closure__",
                "f_globals",
                "f_locals",
                "f_back",
                "gi_frame",
                "cr_frame",
            ):
                raise PermissionError(
                    f"Sandbox security violation: Access to internal attribute '{node.attr}' is prohibited."
                )
            if isinstance(node.value, ast.Name) and node.value.id == "os" and node.attr in _BLOCKED_OS_ATTRS:
                raise PermissionError(
                    f"Sandbox security violation: 'os.{node.attr}' is prohibited in sandbox."
                )
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in ("__import__", "breakpoint", "input"):
                raise PermissionError(
                    f"Sandbox security violation: Calling '{node.func.id}()' is prohibited in sandbox."
                )


def _build_audit_hook_bootstrap(sandbox_dir: Path, target_script: Path) -> str:
    """Build the child-process Python bootstrap that installs a `sys.addaudithook` jail
    restricting all filesystem access to `sandbox_dir` and blocking subprocess/network calls
    before executing `target_script`.
    """
    sandbox_str = json.dumps(str(sandbox_dir.resolve()))
    script_str = json.dumps(str(target_script.resolve()))
    return textwrap.dedent(
        f"""\
        import builtins as _builtins
        import os as _os
        import pathlib as _pathlib
        import runpy as _runpy
        import sys as _sys

        _SANDBOX_ROOT = _pathlib.Path({sandbox_str}).resolve()
        _TARGET_SCRIPT = _pathlib.Path({script_str}).resolve()
        _os.chdir(str(_SANDBOX_ROOT))
        if str(_SANDBOX_ROOT) not in _sys.path:
            _sys.path.insert(0, str(_SANDBOX_ROOT))

        def _check_path(raw_path):
            if raw_path is None or isinstance(raw_path, int):
                return
            try:
                p_str = _os.fsdecode(raw_path)
            except Exception:
                return
            # Allow standard library / site-packages read-only imports (.py, .pyc, .so, .dylib, .pyd)
            p_obj = _pathlib.Path(p_str)
            if not p_obj.is_absolute():
                resolved = (_SANDBOX_ROOT / p_obj).resolve()
            else:
                resolved = p_obj.resolve()
            if resolved == _SANDBOX_ROOT or resolved.is_relative_to(_SANDBOX_ROOT):
                return
            # Allow reading Python runtime / stdlib / venv files outside sandbox
            for prefix in _sys.path + [_sys.prefix, _sys.base_prefix, _sys.exec_prefix]:
                if not prefix:
                    continue
                try:
                    pref_path = _pathlib.Path(prefix).resolve()
                    if pref_path != _SANDBOX_ROOT and resolved.is_relative_to(pref_path):
                        return
                except Exception:
                    pass
            if p_str in ("/dev/null", "/dev/urandom", "/dev/random"):
                return
            raise PermissionError(f"Sandbox security violation: Access to path '{{p_str}}' outside sandbox is prohibited.")

        _orig_open = _builtins.open
        def _sandboxed_open(file, mode="r", *args, **kwargs):
            if isinstance(file, (str, bytes, _os.PathLike)):
                p_str = _os.fsdecode(file)
                p_obj = _pathlib.Path(p_str)
                resolved = (_SANDBOX_ROOT / p_obj).resolve() if not p_obj.is_absolute() else p_obj.resolve()
                is_write = any(m in str(mode) for m in ("w", "a", "x", "+"))
                if is_write and not (resolved == _SANDBOX_ROOT or resolved.is_relative_to(_SANDBOX_ROOT)):
                    raise PermissionError(f"Sandbox security violation: Writing to '{{p_str}}' outside sandbox is prohibited.")
                _check_path(file)
            return _orig_open(file, mode, *args, **kwargs)
        _builtins.open = _sandboxed_open

        _BLOCKED_EVENTS = frozenset({{
            "os.system",
            "os.popen",
            "os.spawn",
            "os.exec",
            "os.fork",
            "os.forkpty",
            "os.kill",
            "os.killpg",
            "os.putenv",
            "os.unsetenv",
            "os.chdir",
            "os.chroot",
            "os.chown",
            "os.chmod",
            "os.link",
            "os.symlink",
            "subprocess.Popen",
            "socket.connect",
            "socket.bind",
            "socket.send",
            "socket.sendto",
            "urllib.Request",
            "http.client.connect",
            "ftplib.connect",
            "smtplib.connect",
            "telnetlib.open",
            "webbrowser.open",
            "ctypes.dlopen",
            "pdb.Pdb",
            " builtins.input",
        }})

        _FS_MUTATION_EVENTS = frozenset({{
            "os.remove",
            "os.unlink",
            "os.rmdir",
            "os.mkdir",
            "os.renames",
            "os.replace",
            "os.truncate",
            "os.utime",
            "os.listdir",
            "os.scandir",
            "glob.glob",
        }})

        def _audit_hook(event, args):
            if event in _BLOCKED_EVENTS or event.startswith(("subprocess.", "socket.", "http.client.", "ftplib.", "smtplib.")):
                raise PermissionError(f"Sandbox security violation: Operation '{{event}}' is prohibited in sandbox.")
            if event == "open" and args:
                path_arg = args[0]
                mode_arg = args[1] if len(args) > 1 else "r"
                _check_path(path_arg)
                if mode_arg and any(m in str(mode_arg) for m in ("w", "a", "x", "+")):
                    if isinstance(path_arg, (str, bytes, _os.PathLike)):
                        p_obj = _pathlib.Path(_os.fsdecode(path_arg))
                        resolved = (_SANDBOX_ROOT / p_obj).resolve() if not p_obj.is_absolute() else p_obj.resolve()
                        if not (resolved == _SANDBOX_ROOT or resolved.is_relative_to(_SANDBOX_ROOT)):
                            raise PermissionError(f"Sandbox security violation: Write access outside sandbox is prohibited.")
            elif event in ("os.rename", "os.replace") and len(args) >= 2:
                _check_path(args[0])
                _check_path(args[1])
            elif event in _FS_MUTATION_EVENTS and args:
                _check_path(args[0])

        _sys.addaudithook(_audit_hook)
        _runpy.run_path(str(_TARGET_SCRIPT), run_name="__main__")
        """
    )


def execute_python(
    code: Optional[str] = None,
    file_path: Optional[str] = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    config: RunnableConfig = None,
) -> str:
    """Execute Python code or a sandbox script file inside the isolated per-user sandbox directory."""
    sandbox_dir = get_user_sandbox_dir(config=config)
    timeout = max(1, min(int(timeout_seconds or DEFAULT_TIMEOUT_SECONDS), MAX_TIMEOUT_SECONDS))

    cleaned_code = (code or "").strip()
    if cleaned_code.startswith("```"):
        cleaned_code = re.sub(r"^```(?:python|py)?\s*", "", cleaned_code)
        cleaned_code = re.sub(r"\s*```$", "", cleaned_code).strip()

    try:
        if file_path and file_path.strip():
            target_script, rel_script = _resolve_sandbox_path(file_path.strip(), sandbox_dir)
            if cleaned_code:
                _validate_sandbox_python_ast(cleaned_code)
                target_script.parent.mkdir(parents=True, exist_ok=True)
                target_script.write_text(cleaned_code, encoding="utf-8")
            else:
                if not target_script.exists() or not target_script.is_file():
                    return json.dumps(
                        {"status": "error", "error": f"File '{file_path}' not found in sandbox."},
                        ensure_ascii=False,
                    )
                existing_source = target_script.read_text(encoding="utf-8", errors="replace")
                _validate_sandbox_python_ast(existing_source)
        else:
            if not cleaned_code:
                return json.dumps(
                    {"status": "error", "error": "Provide either `code` or `file_path` to execute."},
                    ensure_ascii=False,
                )
            _validate_sandbox_python_ast(cleaned_code)
            target_script = sandbox_dir / "_sandbox_runner_script.py"
            rel_script = "_sandbox_runner_script.py"
            target_script.write_text(cleaned_code, encoding="utf-8")
    except SyntaxError as syn_err:
        return json.dumps(
            {
                "status": "error",
                "error": f"SyntaxError: {syn_err.msg} (line {syn_err.lineno})",
            },
            ensure_ascii=False,
        )
    except (PermissionError, ValueError) as sec_err:
        return json.dumps(
            {
                "status": "error",
                "error": str(sec_err),
            },
            ensure_ascii=False,
        )

    bootstrap_code = _build_audit_hook_bootstrap(sandbox_dir=sandbox_dir, target_script=target_script)
    bootstrap_file = sandbox_dir / "_sandbox_runner_bootstrap.py"
    bootstrap_file.write_text(bootstrap_code, encoding="utf-8")

    # Scrubbed environment so child process cannot read host secrets or API keys
    safe_env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(sandbox_dir),
        "TMPDIR": str(sandbox_dir),
        "TEMP": str(sandbox_dir),
        "TMP": str(sandbox_dir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONIOENCODING": "utf-8",
        "LANG": "en_US.UTF-8",
    }

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-B", str(bootstrap_file)],
            cwd=str(sandbox_dir),
            env=safe_env,
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        stdout_str = (proc.stdout or "")[:MAX_SANDBOX_OUTPUT_CHARS]
        stderr_str = (proc.stderr or "")[:MAX_SANDBOX_OUTPUT_CHARS]
        status = "success" if proc.returncode == 0 else "error"
        return json.dumps(
            {
                "status": status,
                "exit_code": proc.returncode,
                "script": rel_script,
                "stdout": stdout_str,
                "stderr": stderr_str if stderr_str else None,
                "execution_time_ms": elapsed_ms,
                "sandbox_files": _list_sandbox_files(sandbox_dir),
            },
            ensure_ascii=False,
            indent=2,
        )
    except subprocess.TimeoutExpired as timeout_exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        partial_out = (timeout_exc.stdout or "") if isinstance(timeout_exc.stdout, str) else ""
        return json.dumps(
            {
                "status": "timeout",
                "error": f"Execution timed out after {timeout} seconds.",
                "stdout": partial_out[:MAX_SANDBOX_OUTPUT_CHARS] if partial_out else None,
                "execution_time_ms": elapsed_ms,
                "sandbox_files": _list_sandbox_files(sandbox_dir),
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as exc:
        return json.dumps(
            {
                "status": "error",
                "error": f"Sandbox execution error: {str(exc)}",
            },
            ensure_ascii=False,
        )
    finally:
        # Clean up temporary runner files while preserving user-created files in sandbox
        for temp_name in ("_sandbox_runner_bootstrap.py", "_sandbox_runner_script.py"):
            temp_path = sandbox_dir / temp_name
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass


async def execute_python_async(
    code: Optional[str] = None,
    file_path: Optional[str] = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    config: RunnableConfig = None,
) -> str:
    """Non-blocking async wrapper for `execute_python`."""
    return await asyncio.to_thread(
        execute_python,
        code=code,
        file_path=file_path,
        timeout_seconds=timeout_seconds,
        config=config,
    )


def get_execute_python_tool() -> StructuredTool:
    """Return the LangChain StructuredTool for `execute_python`."""
    return StructuredTool.from_function(
        func=execute_python,
        coroutine=execute_python_async,
        name="execute_python",
        description=(
            "Execute Python code or a Python script file inside an isolated sandbox workspace. "
            "Can read, process, and generate files in the same sandbox directory used by `ls`, `read_file`, "
            "`write_file`, and `edit_file`. Returns `stdout`, `stderr`, `exit_code`, and `sandbox_files`."
        ),
        args_schema=ExecutePythonInput,
    )
