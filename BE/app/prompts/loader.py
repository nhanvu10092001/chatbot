"""Markdown prompt loader with YAML frontmatter stripping and mtime-aware caching."""

import logging
import re
import yaml
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent
_PROMPT_CACHE: Dict[Path, Tuple[float, str]] = {}

_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n([\s\S]*?)\r?\n---\s*\r?\n", re.MULTILINE)


def get_prompts_dir() -> Path:
    """Return the root directory containing Markdown (.md) prompt files."""
    return _PROMPTS_DIR


def _strip_frontmatter(raw_text: str) -> str:
    """Strip optional YAML frontmatter block (`--- ... ---`) at the top of a Markdown file."""
    return _FRONTMATTER_RE.sub("", raw_text, count=1).strip()


def _parse_frontmatter_and_body(raw_text: str) -> Tuple[Dict[str, Any], str]:
    """Parse optional YAML frontmatter and Markdown body."""
    m = _FRONTMATTER_RE.match(raw_text)
    if not m:
        return {}, raw_text.strip()
    try:
        meta = yaml.safe_load(m.group(1)) or {}
        if not isinstance(meta, dict):
            meta = {}
    except Exception:
        meta = {}
    body = _FRONTMATTER_RE.sub("", raw_text, count=1).strip()
    return meta, body


def load_builtin_skills() -> List[Dict[str, Any]]:
    """Load all built-in Markdown skills from `BE/app/prompts/skills/*.md`."""
    skills_dir = _PROMPTS_DIR / "skills"
    if not skills_dir.is_dir():
        return []

    skills: List[Dict[str, Any]] = []
    for md_file in sorted(skills_dir.glob("*.md")):
        try:
            raw = md_file.read_text(encoding="utf-8")
            meta, body = _parse_frontmatter_and_body(raw)
            slug = str(meta.get("slug") or md_file.stem.replace("_", "-")).strip()
            skills.append(
                {
                    "id": f"builtin:{slug}",
                    "slug": slug,
                    "name": str(meta.get("name") or md_file.stem.replace("_", " ").title()),
                    "description": str(meta.get("description") or ""),
                    "icon": str(meta.get("icon") or "sparkles"),
                    "category": str(meta.get("category") or "general"),
                    "recommended_tools": list(meta.get("recommended_tools") or []),
                    "system_prompt": body,
                    "is_builtin": True,
                    "is_enabled": True,
                }
            )
        except Exception as e:
            logger.warning(f"Failed to load built-in skill '{md_file.name}': {e}")
    return skills


def get_skill_prompt_by_id_or_slug(skill_id_or_slug: str) -> Optional[Dict[str, Any]]:
    """Resolve a built-in or custom DB skill by its ID or slug."""
    target = (skill_id_or_slug or "").strip()
    if not target:
        return None
    clean_slug = target.removeprefix("builtin:").removeprefix("/")

    for b_skill in load_builtin_skills():
        if b_skill["id"] == target or b_skill["slug"] == clean_slug:
            return b_skill

    try:
        from app.database import SessionLocal
        from app.models import CustomSkill

        db = SessionLocal()
        try:
            rec = (
                db.query(CustomSkill)
                .filter(
                    (CustomSkill.id == target)
                    | (CustomSkill.slug == clean_slug)
                    | (CustomSkill.name == target)
                )
                .first()
            )
            if rec and rec.is_enabled:
                return {
                    "id": rec.id,
                    "slug": rec.slug,
                    "name": rec.name,
                    "description": rec.description or "",
                    "icon": rec.icon or "sparkles",
                    "category": rec.category or "custom",
                    "recommended_tools": rec.recommended_tools or [],
                    "system_prompt": rec.system_prompt,
                    "is_builtin": False,
                    "is_enabled": bool(rec.is_enabled),
                }
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"Custom skill DB lookup skipped for '{target}': {e}")

    return None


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
