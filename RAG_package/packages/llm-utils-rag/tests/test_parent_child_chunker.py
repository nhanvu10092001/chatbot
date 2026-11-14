"""Unit tests for structure-aware ParentChildChunker."""

import pytest
from langchain_core.documents import Document

from llm_utils_rag.utils.chunking.parent_child_chunker import ParentChildChunker


def test_parent_child_chunker_default_sizes():
    chunker = ParentChildChunker()
    assert chunker.parent_chunk_size == 5000
    assert chunker.parent_chunk_overlap == 500
    assert chunker.child_chunk_size == 1000
    assert chunker.child_chunk_overlap == 100


def test_structure_aware_heading_hierarchy_and_breadcrumbs():
    doc_text = (
        "# Chương 1: Giới thiệu hệ thống\n\n"
        "Đoạn mở đầu cho chương 1 giới thiệu tổng quan hệ thống.\n\n"
        "## 1.1 Mục tiêu và Phạm vi\n\n"
        "Mục tiêu là xây dựng hệ thống chatbot hỗ trợ đa tài liệu.\n\n"
        "### 1.1.1 Yêu cầu phi chức năng\n\n"
        "Hệ thống phải đảm bảo tính bảo mật và thời gian phản hồi dưới 1 giây.\n"
    )

    doc = Document(page_content=doc_text, metadata={"source": "test_doc.md", "file_id": "file_123"})
    chunker = ParentChildChunker(parent_chunk_size=5000, child_chunk_size=1000)

    children = chunker.split_documents([doc])
    assert len(children) > 0

    # Verify structure metadata
    first_child = children[0]
    assert "header_path" in first_child.metadata
    assert "Chương 1: Giới thiệu hệ thống" in first_child.metadata["header_path"]

    # Verify context breadcrumb injection into child text
    assert first_child.page_content.startswith("[Ngữ cảnh: ")

    # Verify parent expansion
    parents = chunker.expand_to_parents(children)
    assert len(parents) == 1
    assert parents[0].metadata["hierarchy_level"] == "parent"
    assert "header_path" in parents[0].metadata
    # Parent content does NOT have breadcrumb prefix injected, preserves clean text
    assert not parents[0].page_content.startswith("[Ngữ cảnh:")


def test_table_structure_preservation():
    table_markdown = (
        "# Báo cáo số liệu\n\n"
        "Dưới đây là bảng số liệu tài chính:\n\n"
        "| Tháng | Doanh thu | Chi phí | Lợi nhuận |\n"
        "|---|---|---|---|\n"
        "| Tháng 1 | 100tr | 50tr | 50tr |\n"
        "| Tháng 2 | 120tr | 60tr | 60tr |\n"
        "| Tháng 3 | 150tr | 70tr | 80tr |\n"
    )

    doc = Document(page_content=table_markdown, metadata={"source": "report.md"})
    chunker = ParentChildChunker(parent_chunk_size=5000, child_chunk_size=1000)

    children = chunker.split_documents([doc])
    assert len(children) >= 1
    for child in children:
        assert child.metadata["table_detected"] is True
