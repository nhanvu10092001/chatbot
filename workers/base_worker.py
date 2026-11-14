"""Base worker with retry logic, DLQ routing, and HMAC-signed webhook callbacks."""

import json
import hashlib
import hmac as hmac_mod
import logging
import os
import time
from abc import abstractmethod

import httpx

from mq import create_factory
from mq.abs_interface.abs_consumer import AbstractConsumer
from workers.worker_config import worker_settings

logger = logging.getLogger("workers.base")


class TaskCancelledException(Exception):
    """Raised when a worker task is cancelled because the entity was deleted or marked for deletion."""
    pass


class BaseWorker(AbstractConsumer):
    """
    Production-grade base worker with:
    - Configurable max retries with exponential backoff
    - Dead Letter Queue (DLQ) routing for permanently failed messages
    - HMAC-SHA256 signed webhook callback to API
    - Structured logging with correlation IDs
    """

    def __init__(self, consumer, topic_name: str):
        super().__init__(consumer)
        self.topic_name = topic_name
        self._dlq_producer = None

    @property
    def dlq_topic(self) -> str:
        return f"{self.topic_name}.dlq"

    def _get_dlq_producer(self):
        if self._dlq_producer is None:
            os.environ.setdefault("MQ_BROKER_URL", worker_settings.mq_broker_url)
            factory = create_factory(worker_settings.mq_type)
            self._dlq_producer = factory.create_producer(self.dlq_topic)
        return self._dlq_producer

    def _send_to_dlq(self, message_data: dict, error: str):
        """Route a permanently failed message to the DLQ topic."""
        dlq_payload = {
            **message_data,
            "dlq_error": error,
            "dlq_timestamp": time.time(),
            "dlq_retry_count": message_data.get("dlq_retry_count", 0),
        }
        try:
            self._get_dlq_producer().send(dlq_payload)
            logger.warning(
                f"Message sent to DLQ '{self.dlq_topic}': "
                f"doc_id={message_data.get('doc_id')} error={error}"
            )
        except Exception as e:
            logger.error(f"Failed to send to DLQ: {e}")

    def _sign_and_send_webhook(self, payload: dict):
        """POST an HMAC-SHA256 signed completion webhook to the API server."""
        url = (
            f"{worker_settings.webhook_base_url}"
            f"/api/internal/webhooks/task-complete"
        )

        # Sign the payload
        timestamp = str(int(time.time()))
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        message = f"{timestamp}.{canonical}".encode("utf-8")
        signature = hmac_mod.new(
            worker_settings.webhook_secret.encode("utf-8"),
            message,
            hashlib.sha256,
        ).hexdigest()

        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Signature": signature,
            "X-Webhook-Timestamp": timestamp,
        }

        try:
            resp = httpx.post(
                url,
                content=canonical.encode("utf-8"),
                headers=headers,
                timeout=worker_settings.webhook_timeout,
            )
            resp.raise_for_status()
            logger.info(
                f"Webhook sent: doc_id={payload.get('doc_id')} "
                f"status={payload.get('status')} → HTTP {resp.status_code}"
            )
        except httpx.HTTPStatusError as e:
            logger.error(
                f"Webhook rejected by API: {e.response.status_code} "
                f"{e.response.text}"
            )
        except Exception as e:
            logger.error(f"Webhook delivery failed: {e}")

    def _process(self, message, **kwargs):
        """Parse message and delegate to subclass with retry/DLQ handling."""
        try:
            if isinstance(message, dict):
                data = message
            else:
                raw = getattr(message, "value", message)
                if isinstance(raw, (bytes, bytearray)):
                    raw = raw.decode("utf-8")
                data = json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            logger.error(f"Failed to decode message: {e}")
            return

        attempt = data.get("attempt", 1)
        max_retries = data.get("max_retries", worker_settings.mq_max_retries)
        doc_id = data.get("doc_id", "unknown")
        correlation_id = data.get("correlation_id", "")

        logger.info(
            f"Processing {data.get('task_type', '?')} task: "
            f"doc_id={doc_id} attempt={attempt}/{max_retries} "
            f"cid={correlation_id}"
        )

        if self.should_skip(data):
            logger.info(
                f"Skipping task {data.get('task_type', '?')} for doc_id={doc_id} (pre-check indicated task is cancelled or deleted)."
            )
            return

        # Notify the API that the worker has picked up the task (attempt 1 only
        # to avoid flooding on retries; retries keep the previous "processing" status).
        if attempt == 1:
            self._sign_and_send_webhook(
                {
                    "task_type": data.get("task_type", "index"),
                    "doc_id": str(doc_id),
                    "status": "processing",
                    "correlation_id": correlation_id,
                }
            )

        try:
            result = self.execute(data)
            status = result.get("status", "indexed") if isinstance(result, dict) else "indexed"
            if status in ("skipped", "cancelled"):
                logger.info(
                    f"Task {data.get('task_type', '?')} for doc_id={doc_id} ended with status '{status}'; skipping webhook callback."
                )
                return

            error_msg = result.get("error") if status == "failed" else None

            # Success or Failure result → send HMAC-signed webhook
            self._sign_and_send_webhook(
                {
                    "task_type": data["task_type"],
                    "doc_id": str(doc_id),
                    "status": status,
                    "error": error_msg,
                    "chunk_count": result.get("chunk_count"),
                    "extras": result.get("extras"),
                    "correlation_id": correlation_id,
                }
            )

        except TaskCancelledException as e:
            logger.info(
                f"Task {data.get('task_type', '?')} for doc_id={doc_id} was cancelled during execution: {e}. "
                "Aborting cleanly without retry or DLQ."
            )
            return

        except Exception as e:
            error_str = str(e)
            # If the storage object key is missing (e.g. file was deleted before/during processing),
            # do not retry or spam DLQ - abort cleanly.
            if "NoSuchKey" in error_str or "does not exist" in error_str.lower():
                logger.warning(
                    f"Task doc_id={doc_id} aborted without retry because storage key is missing: {e}"
                )
                return

            logger.error(
                f"Task failed: doc_id={doc_id} attempt={attempt} error={e}",
                exc_info=True,
            )
            if attempt < max_retries:
                # Re-enqueue with incremented attempt (retry with backoff)
                data["attempt"] = attempt + 1
                backoff = min(2**attempt, 60)
                logger.info(
                    f"Retrying doc_id={doc_id} in {backoff}s "
                    f"(attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(backoff)
                os.environ.setdefault(
                    "MQ_BROKER_URL", worker_settings.mq_broker_url
                )
                factory = create_factory(worker_settings.mq_type)
                producer = factory.create_producer(self.topic_name)
                producer.send(data)
            else:
                # Max retries exhausted → DLQ + failure webhook
                self._send_to_dlq(data, str(e))
                self._sign_and_send_webhook(
                    {
                        "task_type": data["task_type"],
                        "doc_id": doc_id,
                        "status": "failed",
                        "error": str(e)[:500],
                        "correlation_id": correlation_id,
                    }
                )

    def should_skip(self, data: dict) -> bool:
        """Override in subclasses to decide if a task should be skipped without processing or retrying."""
        return False

    @abstractmethod
    def execute(self, data: dict) -> dict:
        """
        Execute the actual task.
        Must return a dict with at least {"status": "..."}.
        Raise an exception to trigger retry logic.
        """
        raise NotImplementedError
