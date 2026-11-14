"""Tests for graceful handling of cancelled/deleted files in worker and webhooks."""

import sys
from unittest.mock import MagicMock, patch

for mod in ("kafka", "kafka.errors", "pika", "pika.exceptions", "redis", "redis.exceptions"):
    if mod not in sys.modules:
        sys.modules[mod] = MagicMock()

import pytest
from botocore.exceptions import ClientError

from workers.base_worker import BaseWorker, TaskCancelledException
from workers.index_worker import IndexWorker
from app.schemas.task_messages import TaskType, DocumentStatus, WebhookTaskComplete


def test_index_worker_should_skip_when_deleting():
    mock_consumer = MagicMock()
    worker = IndexWorker(mock_consumer)

    mock_doc = MagicMock()
    mock_doc.status = "deleting"

    mock_session = MagicMock()
    mock_session.query.return_value.filter.return_value.first.return_value = mock_doc
    mock_session_local = MagicMock()
    mock_session_local.return_value.__enter__.return_value = mock_session

    with patch("app.database.SessionLocal", mock_session_local):
        task_data = {"doc_id": "doc-123", "minio_key": "files/doc-123_test.pdf", "filename": "test.pdf"}
        assert worker.should_skip(task_data) is True


def test_index_worker_get_file_returns_none_on_no_such_key():
    mock_consumer = MagicMock()
    worker = IndexWorker(mock_consumer)

    mock_s3 = MagicMock()
    err_response = {"Error": {"Code": "NoSuchKey", "Message": "The specified key does not exist."}}
    mock_s3.get_object.side_effect = ClientError(err_response, "GetObject")
    worker._get_s3_client = MagicMock(return_value=mock_s3)

    assert worker._get_file_from_minio("files/deleted.pdf") is None


def test_index_worker_execute_skips_when_minio_file_missing():
    mock_consumer = MagicMock()
    worker = IndexWorker(mock_consumer)

    # File not marked as deleting in DB, but missing from MinIO
    worker._is_file_cancelled_or_deleted = MagicMock(return_value=False)
    worker._get_file_from_minio = MagicMock(return_value=None)

    task_data = {
        "doc_id": "doc-456",
        "minio_key": "files/doc-456_missing.pdf",
        "filename": "missing.pdf",
        "file_type": "document",
    }
    result = worker.execute(task_data)
    assert result["status"] == "skipped"
    assert result["reason"] == "minio_key_not_found"


def test_base_worker_does_not_retry_or_dlq_on_no_such_key():
    class TestWorker(BaseWorker):
        def execute(self, data):
            err_response = {"Error": {"Code": "NoSuchKey", "Message": "The specified key does not exist."}}
            raise ClientError(err_response, "GetObject")

    mock_consumer = MagicMock()
    worker = TestWorker(mock_consumer, topic_name="test.topic")
    worker._send_to_dlq = MagicMock()
    worker._sign_and_send_webhook = MagicMock()

    task_data = {
        "task_type": "index",
        "doc_id": "doc-789",
        "attempt": 1,
        "max_retries": 3,
    }

    # Execute _process
    worker._process(task_data)

    # Should NOT have sent to DLQ
    worker._send_to_dlq.assert_not_called()
    # Webhook only sent once for initial "processing" attempt, never sent with "failed"
    for call in worker._sign_and_send_webhook.call_args_list:
        payload = call[0][0]
        assert payload.get("status") != "failed"


def test_index_worker_check_cancellation_raises():
    mock_consumer = MagicMock()
    worker = IndexWorker(mock_consumer)

    # 1. Status 'deleting'
    worker._get_file_db_status = MagicMock(return_value="deleting")
    with pytest.raises(TaskCancelledException):
        worker.check_cancellation("doc-del-1")

    # 2. Status '__not_found__' (hard deleted by DeleteWorker)
    worker._get_file_db_status = MagicMock(return_value="__not_found__")
    with pytest.raises(TaskCancelledException):
        worker.check_cancellation("doc-del-2")

    # 3. Status 'processing' (should not raise)
    worker._get_file_db_status = MagicMock(return_value="processing")
    worker.check_cancellation("doc-ok")  # No exception raised


def test_base_worker_clean_exit_on_task_cancelled_exception():
    class TestCancelledWorker(BaseWorker):
        def execute(self, data):
            raise TaskCancelledException("User requested file deletion")

    mock_consumer = MagicMock()
    worker = TestCancelledWorker(mock_consumer, topic_name="test.topic")
    worker._send_to_dlq = MagicMock()
    worker._sign_and_send_webhook = MagicMock()

    task_data = {
        "task_type": "index",
        "doc_id": "doc-cancel-123",
        "attempt": 1,
        "max_retries": 3,
    }

    # Execute _process
    worker._process(task_data)

    # Should NOT send to DLQ
    worker._send_to_dlq.assert_not_called()

    # Webhook was only called for initial "processing" (attempt 1), never for "failed" or "indexed"
    for call in worker._sign_and_send_webhook.call_args_list:
        payload = call[0][0]
        assert payload.get("status") not in ("failed", "indexed")


def test_indexing_service_sync_aborts_on_cancellation():
    from llm_utils_rag.services.indexing_service import IndexingService

    service = IndexingService(
        config={"extraction": {}, "embeddings": {"provider": "dummy"}}
    )

    cancel_called = []

    def mock_check_cancellation():
        cancel_called.append(True)
        raise TaskCancelledException("Aborted by test")

    context = {
        "action": "index",
        "text_content": "Some text content to index",
        "filename": "test.txt",
        "file_id": "test-uuid-1",
        "check_cancellation": mock_check_cancellation,
    }

    with pytest.raises(TaskCancelledException):
        service.index_sync(context)

    assert len(cancel_called) > 0

