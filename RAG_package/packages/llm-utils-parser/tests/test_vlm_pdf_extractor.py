"""Unit tests for VLMPDFExtractor and structured Markdown preservation."""

from unittest.mock import AsyncMock, MagicMock
import asyncio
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


def test_vlm_pdf_extractor_default_concurrency():
    extractor = VLMPDFExtractor(llm=MagicMock())
    assert extractor.max_concurrency == 8


def test_vlm_pdf_extractor_single_page_sync():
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
    mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content=f"```markdown\n{vlm_markdown}```"))

    extractor = VLMPDFExtractor(llm=mock_llm, dpi=72, max_concurrency=8)
    text, meta = extractor.extract_bytes(pdf_bytes, filename="test.pdf")

    assert meta["extractor"] == "vlm_pdf"
    assert meta["pages"] == 1
    assert meta["vlm_success_count"] == 1
    assert meta["coroutine_concurrency"] == 8
    assert "<!-- Page 1 -->" in text
    assert "$$P := \\{x \\in \\mathbb{R}^n : Ax \\le b, \\; Cx \\le d\\}$$" in text
    assert mock_llm.ainvoke.called


@pytest.mark.asyncio
async def test_vlm_pdf_extractor_multi_page_async():
    # Create a 4-page PDF to test parallel async extraction
    doc = fitz.open()
    for i in range(4):
        page = doc.new_page()
        page.insert_text((50, 72), f"Trang {i + 1} công thức toán...")
    pdf_bytes = doc.tobytes()
    doc.close()

    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(side_effect=lambda msgs: AIMessage(content="### Phần nội dung\n$$x^2 + y^2 = 1$$"))

    extractor = VLMPDFExtractor(llm=mock_llm, dpi=72, max_concurrency=8)
    text, meta = await extractor.aextract_bytes(pdf_bytes, filename="multi.pdf")

    assert meta["pages"] == 4
    assert meta["vlm_success_count"] == 4
    assert meta["coroutine_concurrency"] == 8
    assert mock_llm.ainvoke.call_count == 4
    for i in range(1, 5):
        assert f"<!-- Page {i} -->" in text


def test_vlm_pdf_extractor_fallback_on_error():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Fallback digital text page content")
    pdf_bytes = doc.tobytes()
    doc.close()

    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(side_effect=RuntimeError("VLM API quota exceeded or network failure"))

    extractor = VLMPDFExtractor(llm=mock_llm, dpi=72, max_concurrency=8)
    with pytest.raises(RuntimeError) as exc_info:
        extractor.extract_bytes(pdf_bytes, filename="test.pdf")

    assert "VLM API quota exceeded or network failure" in str(exc_info.value)


def test_vlm_pdf_extractor_cancellation():
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page()
        page.insert_text((50, 72), f"Page {i + 1}")
    pdf_bytes = doc.tobytes()
    doc.close()

    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(side_effect=lambda msgs: AIMessage(content="Page parsed"))

    cancelled_called = []

    def check_cancel():
        cancelled_called.append(True)
        if len(cancelled_called) >= 1:
            raise RuntimeError("Task cancelled by test")

    extractor = VLMPDFExtractor(llm=mock_llm, dpi=72, max_concurrency=1)
    with pytest.raises(RuntimeError) as exc_info:
        extractor.extract_bytes(pdf_bytes, filename="cancel_test.pdf", check_cancellation=check_cancel)

    assert "Task cancelled by test" in str(exc_info.value)

