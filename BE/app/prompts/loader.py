"""Markdown prompt loader with YAML frontmatter stripping and mtime-aware caching."""

import logging
import re
from pathlib import Path
from typing import Any, Dict, Tuple

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent
_PROMPT_CACHE: Dict[Path, Tuple[float, str]] = {}

_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n[\s\S]*?\r?\n---\s*\r?\n", re.MULTILINE)


def get_prompts_dir() -> Path:
    """Return the root directory containing Markdown (.md) prompt files."""
    return _PROMPTS_DIR


def _strip_frontmatter(raw_text: str) -> str:
    """Strip optional YAML frontmatter block (`--- ... ---`) at the top of a Markdown file."""
    return _FRONTMATTER_RE.sub("", raw_text, count=1).strip()


def load_prompt(prompt_path: str, **kwargs: Any) -> str:
    """Load a Markdown prompt file relative to `BE/app/prompts/` (or an absolute path).

    Automatically reloads from disk if the file's modification timestamp (`mtime`) changes,
    strips optional YAML frontmatter, and formats placeholders if `**kwargs` are provided.
    """
    candidate = Path(prompt_path)
    if not candidate.is_absolute():
        candidate = (_PROMPTS_DIR / candidate).resolve()

    if not candidate.is_file():
        raise FileNotFoundError(f"Prompt file not found: {candidate}")

    mtime = candidate.stat().st_mtime
    cached = _PROMPT_CACHE.get(candidate)
    if cached is not None and cached[0] == mtime:
        template = cached[1]
    else:
        raw_content = candidate.read_text(encoding="utf-8")
        template = _strip_frontmatter(raw_content)
        _PROMPT_CACHE[candidate] = (mtime, template)
        logger.debug(f"Loaded prompt template from '{candidate.relative_to(_PROMPTS_DIR)}'")

    if kwargs:
        return template.format(**kwargs)
    return template
