"""Structural locators (page / slide / sheet / code lines) flow into prompt XML and citations."""

from app.agent.context_optimizer import _passage_locator, format_passages_xml
from app.services.citation_context import extract_citations_from_sources


def test_passage_locator_formats():
    assert _passage_locator({"page_start": 3, "page_end": 4}) == "p.3-4"
    assert _passage_locator({"slide_start": 5, "slide_end": 5}) == "slide 5"
    assert _passage_locator({"sheet_name": "Doanh thu"}) == "sheet:Doanh thu"
    assert _passage_locator({"line_start": 10, "line_end": 42}) == "L10-42"
    assert _passage_locator({"locator": "p.7"}) == "p.7"
    assert _passage_locator({}) == ""


def test_format_passages_xml_includes_loc_attribute():
    xml = format_passages_xml(
        passages=[
            {
                "original_id": 1,
                "file_id": "018f3a2b-1234-7000-8000-000000000001",
                "filename": "report.pdf",
                "chunk_id": 2,
                "content": "Revenue grew 10%.",
                "page_start": 3,
                "page_end": 4,
            }
        ],
        query="revenue",
        latency_ms=1,
    )
    assert 'loc="p.3-4"' in xml


def test_parse_citations_from_xml_keeps_locator_out_of_scores():
    from app.services.chat_stream_service import _parse_citations_from_output

    out = '<passage id="1" file="a.xlsx" chunk="0" file_id="abc" loc="sheet:Q1" rerank="0.9">x</passage>'
    cits = _parse_citations_from_output(out)
    assert cits[0]["locator"] == "sheet:Q1"
    assert "loc" not in cits[0]["scores"]


def test_extract_citations_from_sources_has_locator():
    cits = extract_citations_from_sources(
        [{"original_id": 1, "file_id": "f", "filename": "deck.pptx", "chunk_id": 0, "content": "c", "slide_start": 2, "slide_end": 3}]
    )
    assert cits[0]["locator"] == "slide 2-3"
