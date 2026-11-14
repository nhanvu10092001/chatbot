"""Unit test verifying that Rerank, RRF, and MMR scores are removed from LLM prompt text

and returned via MCP _meta / turn context for frontend consumption.
"""

import pytest
from app.agent.context_optimizer import format_passages_xml
from app.services.citation_context import (
    clear_turn_citations,
    extract_citations_from_sources,
    get_turn_citations,
    set_turn_citations,
)


def test_format_passages_xml_omits_scores_by_default():
    passages = [
        {
            "original_id": 1,
            "file_id": "018f3a2b-1234-7000-8000-000000000001",
            "filename": "policy.pdf",
            "chunk_id": 0,
            "content": "This is the return policy.",
            "rerank_score": 0.8951,
            "hybrid_rrf_score": 0.0321,
            "mmr_rank": 1,
        },
        {
            "original_id": 2,
            "file_id": "018f3a2b-1234-7000-8000-000000000002",
            "filename": "terms.docx",
            "chunk_id": 3,
            "content": "These are the terms of service.",
            "relevance_score": 0.7654,
        },
    ]

    clean_xml = format_passages_xml(
        passages=passages,
        query="what is the return policy?",
        latency_ms=12,
        include_scores=False,
    )

    # Clean XML must NOT contain raw score numbers in passage attributes
    assert 'rerank="' not in clean_xml
    assert 'rrf="' not in clean_xml
    assert 'mmr_rank="' not in clean_xml
    assert 'sim="' not in clean_xml
    assert 'Reranker:' not in clean_xml

    # Must contain essential semantic attributes
    assert '<passage id="1" file="policy.pdf" chunk="0" file_id="018f3a2b-1234-7000-8000-000000000001">' in clean_xml
    assert '<passage id="2" file="terms.docx" chunk="3" file_id="018f3a2b-1234-7000-8000-000000000002">' in clean_xml
    assert "This is the return policy." in clean_xml


def test_extract_citations_from_sources_preserves_full_scores():
    sources = [
        {
            "file_id": "018f3a2b-1234-7000-8000-000000000001",
            "filename": "policy.pdf",
            "chunk_id": 0,
            "content": "This is the return policy.",
            "rerank_score": 0.8951,
            "hybrid_rrf_score": 0.0321,
            "mmr_rank": 1,
        },
        {
            "file_id": "018f3a2b-1234-7000-8000-000000000002",
            "filename": "terms.docx",
            "chunk_id": 3,
            "content": "These are the terms of service.",
            "relevance_score": 0.7654,
        },
    ]

    citations = extract_citations_from_sources(sources)

    assert len(citations) == 2
    c1 = citations[0]
    assert c1["id"] == 1
    assert c1["filename"] == "policy.pdf"
    assert c1["score"] == 0.8951
    assert c1["scores"] == {"rerank": 0.8951, "mmr_rank": 1, "rrf": 0.0321}

    c2 = citations[1]
    assert c2["id"] == 2
    assert c2["filename"] == "terms.docx"
    assert c2["score"] == 0.7654
    assert c2["scores"] == {"sim": 0.7654}


def test_turn_citations_context_lifecycle():
    clear_turn_citations()
    assert get_turn_citations() == []

    test_cits = [
        {"id": 1, "filename": "doc.pdf", "score": 0.9, "scores": {"rerank": 0.9}}
    ]
    set_turn_citations(test_cits)
    assert get_turn_citations() == test_cits

    clear_turn_citations()
    assert get_turn_citations() == []
