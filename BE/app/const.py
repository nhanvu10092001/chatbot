"""Global constants and default configurations for the application.

This module centralizes:
- Auth & security configurations (token TTLs, lockout thresholds, cookie names)
- Default seed accounts (Admin, Pro, Fast users) and API keys
- Default upstream LLM model configurations
- Storage & file type extension whitelists and file size limits
- Claude workspace writing styles
- Agent sandbox security bounds, blocked modules, and execution limits
- Memory & task validation constants
- Chat stream & agent tool utility constants
"""

from __future__ import annotations

import ast
import os
from typing import Any, Dict, List, Set

# =====================================================================
# 1. Auth & Security Constants
# =====================================================================

ACCESS_TOKEN_TTL_SECONDS: int = int(os.getenv("AUTH_ACCESS_TOKEN_TTL", "900"))  # 15 minutes
REFRESH_TOKEN_TTL_DAYS: int = int(os.getenv("AUTH_REFRESH_TOKEN_TTL_DAYS", "14"))  # 14 days
REFRESH_COOKIE_NAME: str = "claude_refresh_token"
JWT_ISSUER: str = "claude-workspace"
MAX_FAILED_LOGIN_ATTEMPTS: int = 5
ACCOUNT_LOCKOUT_MINUTES: int = 15
PASSWORD_RESET_TOKEN_TTL_MINUTES: int = 15
TIMESTAMP_TOLERANCE: int = 300  # 5 minutes HMAC replay tolerance

# =====================================================================
# 2. Default Seed Users & API Keys
# =====================================================================

DEFAULT_ADMIN_USER_ID: str = "019a5000-0000-7000-8000-000000000001"
DEFAULT_PRO_USER_ID: str = "019a5000-0000-7000-8000-000000000002"
DEFAULT_FAST_USER_ID: str = "019a5000-0000-7000-8000-000000000003"

DEFAULT_ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin").strip().lower()
DEFAULT_ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "admin123").strip()

DEFAULT_SEED_USERS: List[Dict[str, Any]] = [
    {
        "id": DEFAULT_ADMIN_USER_ID,
        "username": DEFAULT_ADMIN_USERNAME,
        "email": "admin@claude.local",
        "full_name": "System Administrator",
        "raw_password": DEFAULT_ADMIN_PASSWORD,
        "role": "admin",
        "allowed_models": ["*"],
        "default_model": None,
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "id": DEFAULT_PRO_USER_ID,
        "username": "pro_user",
        "email": "pro@claude.local",
        "full_name": "Claude Pro User",
        "raw_password": "ProUser2026!",
        "role": "user",
        "allowed_models": ["*"],
        "default_model": None,
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "id": DEFAULT_FAST_USER_ID,
        "username": "fast_user",
        "email": "fast@claude.local",
        "full_name": "Claude Fast Daily User",
        "raw_password": "FastUser2026!",
        "role": "user",
        "allowed_models": ["*"],
        "default_model": None,
        "allowed_tools": ["*"],
        "is_active": True,
    },
]

DEFAULT_SEED_KEYS: List[Dict[str, Any]] = [
    {
        "user_id": DEFAULT_ADMIN_USER_ID,
        "name": "Master Admin Key",
        "key_value": "sk-claude-admin-master-2026",
        "key_prefix": "sk-claude-admin",
        "role": "admin",
        "allowed_models": ["*"],
        "default_model": None,
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "user_id": DEFAULT_PRO_USER_ID,
        "name": "Claude Pro Workspace Key (Flagship Models)",
        "key_value": "sk-claude-pro-user-2026",
        "key_prefix": "sk-claude-pro",
        "role": "user",
        "allowed_models": ["*"],
        "default_model": None,
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "user_id": DEFAULT_FAST_USER_ID,
        "name": "Claude Fast Daily Key (Haiku & Flash)",
        "key_value": "sk-claude-fast-user-2026",
        "key_prefix": "sk-claude-fast",
        "role": "user",
        "allowed_models": ["*"],
        "default_model": None,
        "allowed_tools": ["*"],
        "is_active": True,
    },
]

# =====================================================================
# 3. Default Upstream Models (STRICT NO FALLBACK - Models must be discovered live)
# =====================================================================

DEFAULT_UPSTREAM_MODELS: List[Dict[str, Any]] = []

# =====================================================================
# 4. Storage & File Type Extensions & Limits
# =====================================================================

DEFAULT_MINIO_BUCKET: str = os.getenv("MINIO_BUCKET", "documents")
MAX_FILE_SIZE: int = 50 * 1024 * 1024  # 50 MB across all supported file types

IMAGE_EXTENSIONS: Set[str] = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".gif",
    ".bmp",
    ".tiff",
    ".tif",
}

SPREADSHEET_EXTENSIONS: Set[str] = {
    ".csv",
    ".xlsx",
    ".xls",
}

PRESENTATION_EXTENSIONS: Set[str] = {
    ".pptx",
    ".ppt",
}

CODE_EXTENSIONS: Set[str] = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".go",
    ".rs",
    ".cpp",
    ".c",
    ".h",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".sql",
    ".sh",
    ".yaml",
    ".yml",
    ".json",
    ".toml",
    ".html",
    ".css",
    ".scss",
    ".xml",
}

DOCUMENT_EXTENSIONS: Set[str] = {
    ".pdf",
    ".txt",
    ".md",
    ".docx",
    ".doc",
    ".rtf",
    ".odt",
}

ALL_ALLOWED_EXTENSIONS: Set[str] = (
    DOCUMENT_EXTENSIONS
    | IMAGE_EXTENSIONS
    | CODE_EXTENSIONS
    | SPREADSHEET_EXTENSIONS
    | PRESENTATION_EXTENSIONS
)

BINARY_CONTAINER_EXTENSIONS: Set[str] = {
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".pptx",
    ".ppt",
    ".zip",
    ".tar",
    ".gz",
    ".bz2",
    ".7z",
    ".rar",
    ".exe",
    ".bin",
    ".iso",
}

# =====================================================================
# 5. Claude Workspace & Response Styles
# =====================================================================

CLAUDE_RESPONSE_STYLES: List[Dict[str, str]] = [
    {
        "id": "normal",
        "name": "Normal",
        "description": "Default Claude responses—balanced, natural, and well-structured.",
        "instruction": "",
    },
    {
        "id": "concise",
        "name": "Concise",
        "description": "Shorter responses & more direct, bulleted answers without fluff.",
        "instruction": (
            "## Response Style: Concise\n"
            "- Be ultra-concise, direct, and high-signal.\n"
            "- Lead with the bottom-line answer immediately.\n"
            "- Use tight bullet points and omit unnecessary preamble or filler."
        ),
    },
    {
        "id": "explanatory",
        "name": "Explanatory",
        "description": "Educational responses with clear step-by-step breakdowns and examples.",
        "instruction": (
            "## Response Style: Explanatory\n"
            "- Adopt a patient, pedagogical, and deeply explanatory tone.\n"
            "- Walk through concepts step by step, explaining the 'why' behind mechanisms.\n"
            "- Include concrete examples or analogies to make complex topics intuitive."
        ),
    },
    {
        "id": "formal",
        "name": "Formal",
        "description": "Clear, structured executive & academic prose for reports and memos.",
        "instruction": (
            "## Response Style: Formal & Executive\n"
            "- Write in polished, objective, executive-level professional prose.\n"
            "- Structure content with clear section headings, precise terminology, and rigorous logic."
        ),
    },
]

# =====================================================================
# 6. Memory & Daily Tasks Validation Constants
# =====================================================================

ALLOWED_MEMORY_CATEGORIES: Set[str] = {"preference", "fact", "project", "contact", "note"}
ALLOWED_TASK_STATUSES: Set[str] = {"todo", "in_progress", "done"}
ALLOWED_TASK_PRIORITIES: Set[str] = {"low", "medium", "high"}

# =====================================================================
# 7. Sandbox & Python Execution Limits & Security Bounds
# =====================================================================

MAX_SANDBOX_FILE_BYTES: int = 2 * 1024 * 1024  # 2 MB per file
MAX_SANDBOX_OUTPUT_CHARS: int = 16000
DEFAULT_TIMEOUT_SECONDS: int = 15
MAX_TIMEOUT_SECONDS: int = 30

FORBIDDEN_HOST_PREFIXES: tuple[str, ...] = (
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

BLOCKED_PYTHON_MODULES: frozenset[str] = frozenset(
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
        "urllib3",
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
        "importlib",
        "inspect",
        "gc",
        "builtins",
        "__builtin__",
    }
)

BLOCKED_OS_ATTRS: frozenset[str] = frozenset(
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

# =====================================================================
# 8. Chat Stream & Agent Tool Utilities
# =====================================================================

INTERNAL_KEYS: frozenset[str] = frozenset(
    ("state", "config", "store", "callbacks", "run_manager", "runtime", "messages")
)
MAX_TOOL_OUTPUT_LEN: int = 10000

WMO_WEATHER_CODES: Dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

FORBIDDEN_AST_NODES: tuple[type, ...] = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Raise,
    ast.Delete,
)

SAFE_BUILTINS: Dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bin": bin,
    "bool": bool,
    "chr": chr,
    "dict": dict,
    "divmod": divmod,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "format": format,
    "frozenset": frozenset,
    "hex": hex,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "oct": oct,
    "ord": ord,
    "pow": pow,
    "range": range,
    "repr": repr,
    "reversed": reversed,
    "round": round,
    "set": set,
    "slice": slice,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "print": print,
    "True": True,
    "False": False,
    "None": None,
}
