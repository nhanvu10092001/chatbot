"""Unit tests for VLMPDFExtractor and structured Markdown preservation."""

from unittest.mock import MagicMock
import fitz
import pytest
from langchain_core.messages import AIMessage

from llm_utils_parser.vlm_pdf_extractor import VLMPDFExtractor, _clean_markdown_output


def test_clean_markdown_output():
    raw = "```markdown\n# Header\n$$A = B$$\n```"
    assert _clean_markdown_output(raw) == "# Header\n$$A = B$$"

    raw2 = "```\nInline $x \\in R$\n```"
    assert _clean_markdown_output(raw2) == "Inline $x \\in R$"

    raw3 = "Simple text without backticks"
    assert _clean_markdown_output(raw3) == "Simple text without backticks"


def test_vlm_pdf_extractor_single_page():
    # Create a simple in-memory 1-page PDF using PyMuPDF
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Một đa diện (polyhedron) sốhữu hạn...")
    pdf_bytes = doc.tobytes()
    doc.close()

    # Mock LLM that returns clean markdown with LaTeX
    mock_llm = MagicMock()
    vlm_markdown = (
        "## Định nghĩa Đa diện\n\n"
        "Một đa diện (polyhedron) được định nghĩa là tập nghiệm của một số hữu hạn...\n\n"
        "$$P := \\{x \\in \\mathbb{R}^n : Ax \\le b, \\; Cx \\le d\\}$$\n"
    )
    mock_llm.invoke.return_value = AIMessage(content=f"```markdown\n{vlm_markdown}```")

    extractor = VLMPDFExtractor(llm=mock_llm, dpi=72, max_concurrency=1)
    text, meta = extractor.extract_bytes(pdf_bytes, filename="test.pdf")

    assert meta["extractor"] == "vlm_pdf"
    assert meta["pages"] == 1
    assert meta["vlm_success_count"] == 1
    assert "<!-- Page 1 -->" in text
    assert "$$P := \\{x \\in \\mathbb{R}^n : Ax \\le b, \\; Cx \\le d\\}$$" in text
    assert mock_llm.invoke.called


def test_vlm_pdf_extractor_fallback_on_error():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Fallback digital text page content")
    pdf_bytes = doc.tobytes()
    doc.close()

    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = RuntimeError("VLM API quota exceeded or network failure")

    extractor = VLMPDFExtractor(llm=mock_llm, dpi=72, max_concurrency=1)
    text, meta = extractor.extract_bytes(pdf_bytes, filename="test.pdf")

    assert meta["extractor"] == "vlm_pdf"
    assert meta["vlm_success_count"] == 0
    assert meta["fallback_count"] == 1
    assert "Fallback digital text page content" in text
