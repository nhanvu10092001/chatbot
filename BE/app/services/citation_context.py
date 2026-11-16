"""Turn-scoped Citation & Score Context for MCP Tools and Frontend Streaming.

Stores structured citations with retrieval scores (rerank_score, hybrid_rrf_score,
mmr_rank, relevance_score) in an asyncio/thread-safe ContextVar. This allows MCP
tools to return clean, score-free passages to the LLM agent prompt while preserving
full score metadata for frontend citation modals and UI badges.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Dict, List, Optional

_current_turn_citations: ContextVar[List[Dict[str, Any]]] = ContextVar(
    "_current_turn_citations", default=[]
)


def _source_locator(src: dict) -> str:
    """Page/slide/sheet/line locator string for a retrieval source (empty when unknown)."""
    try:
        from app.agent.context_optimizer import _passage_locator

        return _passage_locator(src)
    except Exception:
        return str(src.get("locator") or "")


def set_turn_citations(citations: List[Dict[str, Any]]) -> None:
    """Store structured citations with full scores for the current request turn."""
    _current_turn_citations.set(list(citations or []))


def get_turn_citations() -> List[Dict[str, Any]]:
    """Retrieve structured citations for the current request turn."""
    return list(_current_turn_citations.get() or [])


def clear_turn_citations() -> None:
    """Reset the turn citations context."""
    _current_turn_citations.set([])


def extract_citations_from_sources(sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract structured citations with scores (rerank, rrf, mmr, sim) from raw retrieval sources."""
    citations: List[Dict[str, Any]] = []
    if not sources:
        return citations

    for idx, src in enumerate(sources, start=1):
        if not isinstance(src, dict):
            continue

        file_id = src.get("file_id") or src.get("unique_filename") or ""
        fname = src.get("filename", "unknown")
        chunk_id = src.get("chunk_id", 0)
        content = (src.get("content") or "").strip()

        score_dict: Dict[str, Any] = {}
        if src.get("rerank_score") is not None:
            try:
                score_dict["rerank"] = round(float(src["rerank_score"]), 4)
            except (ValueError, TypeError):
                score_dict["rerank"] = src["rerank_score"]

        if src.get("mmr_rank") is not None:
            score_dict["mmr_rank"] = src["mmr_rank"]

        if src.get("hybrid_rrf_score") is not None:
            try:
                score_dict["rrf"] = round(float(src["hybrid_rrf_score"]), 4)
            except (ValueError, TypeError):
                score_dict["rrf"] = src["hybrid_rrf_score"]
        elif src.get("relevance_score") is not None:
            try:
                score_dict["sim"] = round(float(src["relevance_score"]), 4)
            except (ValueError, TypeError):
                score_dict["sim"] = src["relevance_score"]

        primary_score = (
            score_dict.get("rerank")
            or score_dict.get("rrf")
            or score_dict.get("sim")
            or 1.0
        )
        try:
            numeric_score = float(primary_score)
        except (ValueError, TypeError):
            numeric_score = 1.0

        citations.append(
            {
                "id": idx,
                "file_id": file_id,
                "filename": fname,
                "chunk_id": chunk_id,
                "scores": score_dict,
                "score": numeric_score,
                "content": content[:1500],
                "locator": _source_locator(src),
            }
        )

    citations.sort(key=lambda c: c["id"])
    return citations
