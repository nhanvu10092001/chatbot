"""Externalized Markdown prompt templates and loader utilities."""

from app.prompts.loader import (
    load_prompt,
    get_prompts_dir,
    load_builtin_skills,
    get_skill_prompt_by_id_or_slug,
)

__all__ = [
    "load_prompt",
    "get_prompts_dir",
    "load_builtin_skills",
    "get_skill_prompt_by_id_or_slug",
]
