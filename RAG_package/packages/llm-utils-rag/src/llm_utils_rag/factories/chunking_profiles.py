"""Per-file-type chunking profiles.

Different data types need different chunking: prose wants heading-aware sections,
code wants function/class boundaries, spreadsheets want row boundaries with headers
repeated, slide decks want slide boundaries. This module resolves a ready-to-use
``chunking_config`` (for ``ChunkerFactory`` / ``IndexingService``) from a filename.

All profiles use the ``parent_child`` provider so query-time parent expansion keeps
working uniformly; they differ in ``content_kind``, separators and sizes.

Sizes are expressed in **tokens of the embedding model** by default
(``length_unit="tokens"``). Vietnamese text tokenizes at ~2.8 chars/token vs ~5 for
English with BERT-style tokenizers, so char-based sizes produce very uneven chunks.
"""

from __future__ import annotations

import copy
import os
from typing import Any, Dict, Optional

from ..utils.chunking.code_chunker import EXTENSION_TO_LANGUAGE

# Extension groups → content kind
_SPREADSHEET_EXTS = {".xlsx", ".xls", ".xlsm", ".xltx", ".xltm", ".csv", ".tsv"}
_PRESENTATION_EXTS = {".pptx", ".ppt"}
_EXTRA_CODE_EXTS = {
    ".sh": "", ".bash": "", ".zsh": "", ".sql": "", ".r": "", ".dart": "", ".m": "",
    ".mm": "", ".jl": "", ".groovy": "", ".clj": "", ".cljs": "", ".erl": "", ".fs": "",
    ".vb": "", ".v": "", ".sv": "", ".vhd": "", ".vhdl": "", ".nim": "", ".cxx": "cpp",
}
# Not code even though LangChain has separators for them
_NON_CODE_EXTS = {".html", ".htm", ".rst", ".tex", ".md", ".mdx"}

# Token budgets per content kind (parent / child). nomic-embed-text-v1.5 handles 8192
# tokens, so these are chosen for retrieval precision, not model limits.
DEFAULT_PROFILES: Dict[str, Dict[str, int]] = {
    "text": {
        "parent_chunk_size": 1500,
        "parent_chunk_overlap": 150,
        "child_chunk_size": 320,
        "child_chunk_overlap": 40,
    },
    "code": {
        "parent_chunk_size": 1500,
        "parent_chunk_overlap": 100,
        "child_chunk_size": 400,
        "child_chunk_overlap": 40,
    },
    "spreadsheet": {
        "parent_chunk_size": 1500,
        "parent_chunk_overlap": 0,
        "child_chunk_size": 320,
        "child_chunk_overlap": 0,
    },
    "presentation": {
        "parent_chunk_size": 1500,
        "parent_chunk_overlap": 100,
        "child_chunk_size": 320,
        "child_chunk_overlap": 40,
    },
}

# Equivalent char budgets when no tokenizer is wanted (legacy behaviour for text)
_CHAR_PROFILES: Dict[str, Dict[str, int]] = {
    "text": {"parent_chunk_size": 5000, "parent_chunk_overlap": 500, "child_chunk_size": 1000, "child_chunk_overlap": 100},
    "code": {"parent_chunk_size": 5000, "parent_chunk_overlap": 300, "child_chunk_size": 1500, "child_chunk_overlap": 150},
    "spreadsheet": {"parent_chunk_size": 5000, "parent_chunk_overlap": 0, "child_chunk_size": 1000, "child_chunk_overlap": 0},
    "presentation": {"parent_chunk_size": 5000, "parent_chunk_overlap": 300, "child_chunk_size": 1000, "child_chunk_overlap": 100},
}


def detect_content_kind(filename: Optional[str], file_type: Optional[str] = None) -> Dict[str, Optional[str]]:
    """Return ``{"content_kind": ..., "language": ...}`` for a filename / storage file_type."""
    ext = os.path.splitext(filename or "")[1].lower()
    ft = (file_type or "").lower()

    if ext in _SPREADSHEET_EXTS or ft == "spreadsheet":
        return {"content_kind": "spreadsheet", "language": None}
    if ext in _PRESENTATION_EXTS or ft == "presentation":
        return {"content_kind": "presentation", "language": None}
    if ext not in _NON_CODE_EXTS:
        if ext in EXTENSION_TO_LANGUAGE:
            return {"content_kind": "code", "language": EXTENSION_TO_LANGUAGE[ext]}
        if ext in _EXTRA_CODE_EXTS:
            return {"content_kind": "code", "language": _EXTRA_CODE_EXTS[ext] or None}
        if ft == "code":
            return {"content_kind": "code", "language": None}
    return {"content_kind": "text", "language": None}


def resolve_chunking_profile(
    filename: Optional[str],
    file_type: Optional[str] = None,
    *,
    length_unit: str = "tokens",
    tokenizer: Optional[str] = None,
    overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a ``chunking_config`` dict tailored to the file's data type.

    Args:
        filename: Original filename (extension drives routing).
        file_type: Optional storage category (``document|code|spreadsheet|presentation``).
        length_unit: ``"tokens"`` (default) or ``"chars"``.
        tokenizer: HF model id of the embedding model used for token counting
            (falls back to tiktoken / approximation when unavailable).
        overrides: Optional per-kind overrides, e.g. ``{"code": {"child_chunk_size": 500}}``
            or flat keys applied to every kind.

    Returns:
        ``{"provider": "parent_child", "parent_child": {...}}``
    """
    kind_info = detect_content_kind(filename, file_type)
    kind = kind_info["content_kind"] or "text"
    unit = "tokens" if (length_unit or "").lower() == "tokens" else "chars"

    base = DEFAULT_PROFILES if unit == "tokens" else _CHAR_PROFILES
    params: Dict[str, Any] = copy.deepcopy(base[kind])
    params.update(
        {
            "content_kind": kind,
            "length_unit": unit,
        }
    )
    if kind_info.get("language"):
        params["language"] = kind_info["language"]
    if tokenizer and unit == "tokens":
        params["tokenizer"] = tokenizer

    if overrides:
        flat = {k: v for k, v in overrides.items() if not isinstance(v, dict)}
        params.update(flat)
        per_kind = overrides.get(kind)
        if isinstance(per_kind, dict):
            params.update(per_kind)

    return {"provider": "parent_child", "parent_child": params}
