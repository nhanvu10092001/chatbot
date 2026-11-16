"""Unit & Integration tests for VLM PDF Parser + Hierarchical ParentChild chunking pipeline."""

import sys
from unittest.mock import MagicMock, patch

# Mock kafka, pika & redis modules if not installed in current test virtualenv
for mod in ("kafka", "kafka.errors", "pika", "pika.exceptions", "redis", "redis.exceptions"):
    if mod not in sys.modules:
        sys.modules[mod] = MagicMock()

import fitz
import pytest

from app.schemas.task_messages import IndexTaskMessage, TaskType
from workers.index_worker import IndexWorker


def test_index_task_message_schema():
    msg = IndexTaskMessage(
        doc_id="019318a2-9b2f-7d1a-8e2b-123456789abc",
        file_type="document",
        mime_type="application/pdf",
        minio_key="raw/test.pdf",
        filename="test.pdf",
        llm_config={
            "provider": "google_genai",
            "model": "gemini-2.0-flash",
            "api_key": "AIzaSyD-mock",
            "temperature": 0.0,
        },
        parsing_strategy="vlm",
    )
    dumped = msg.model_dump()
    assert dumped["task_type"] == TaskType.INDEX
    assert dumped["parsing_strategy"] == "vlm"
    assert dumped["llm_config"]["provider"] == "google_genai"
    assert dumped["llm_config"]["model"] == "gemini-2.0-flash"


def test_index_worker_vlm_pdf_pipeline():
    # 1. Create a 1-page PDF
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Một đa diện polyhedron định nghĩa...")
    pdf_bytes = doc.tobytes()
    doc.close()

    # 2. Mock consumer and worker
    mock_consumer = MagicMock()
    worker = IndexWorker(mock_consumer)

    # Mock MinIO fetch
    worker._get_file_from_minio = MagicMock(return_value=pdf_bytes)

    # Mock LLM instance created from llm_config
    mock_llm = MagicMock()
    mock_llm.model = "gemini-2.0-flash"

    # Mock indexing service
    mock_indexing_service = MagicMock()
    mock_indexing_service.index_sync.return_value = {
        "status": "success",
        "indexed_documents": 3,
        "chunking_metadata": {"chunks_count": 3},
    }
    mock_services = MagicMock()
    mock_services.indexing_service = mock_indexing_service
    worker._get_services = MagicMock(return_value=mock_services)

    extracted_markdown = (
        "## Định nghĩa Đa diện\n\n"
        "Một đa diện (polyhedron) được định nghĩa là tập nghiệm của một số hữu hạn...\n\n"
        "$$P := \\{x \\in \\mathbb{R}^n : Ax \\le b; \\; Cx \\le d\\}$$\n"
    )

    with patch("workers.index_worker.IndexWorker._resolve_llm", return_value=mock_llm), \
         patch("workers.index_worker.IndexWorker._is_file_cancelled_or_deleted", return_value=False), \
         patch("llm_utils_parser.vlm_pdf_extractor.VLMPDFExtractor.extract_bytes", return_value=(extracted_markdown, {"extractor": "vlm_pdf", "pages": 1})):

        task_data = {
            "doc_id": "019318a2-9b2f-7d1a-8e2b-123456789abc",
            "minio_key": "raw/test.pdf",
            "filename": "da_dien.pdf",
            "file_type": "document",
            "mime_type": "application/pdf",
            "llm_config": {
                "provider": "google_genai",
                "model": "gemini-2.0-flash",
                "api_key": "AIzaSyD-mock",
            },
            "parsing_strategy": "vlm",
        }

        result = worker.execute(task_data)

        assert result["status"] == "indexed"
        assert result["chunk_count"] == 3
        assert result["extras"]["chunking"]["provider"] == "parent_child"
        assert result["extras"]["extractor"] == "vlm_pdf"
        assert "$$P := \\{x \\in \\mathbb{R}^n : Ax \\le b; \\; Cx \\le d\\}$$" in result["extras"]["content_preview"]

        # Verify index_sync was called with the per-data-type chunking profile
        # (resolved by IndexingService into token-sized parent_child for documents)
        call_args = mock_indexing_service.index_sync.call_args[0][0]
        assert call_args["text_content"] == extracted_markdown
        assert call_args["chunking_config"] == {"provider": "profile", "file_type": "document"}
