"""Message Queue producer service for dispatching background tasks."""

import json
import logging
import os
import threading
from typing import Optional

from app.config import settings

logger = logging.getLogger("BE.services.mq_producer")

_producer_instance: Optional["MQProducerService"] = None
_lock = threading.Lock()


class MQProducerService:
    """Thread-safe singleton wrapper around mq_packages producer."""

    def __init__(self):
        # Set MQ_BROKER_URL env var for mq_packages factory
        os.environ.setdefault("MQ_BROKER_URL", settings.mq_broker_url)
        from mq import create_factory
        self.factory = create_factory(settings.mq_type)
        self._producers = {}

    def _get_producer(self, topic_name: str):
        if topic_name not in self._producers:
            self._producers[topic_name] = self.factory.create_producer(topic_name)
        return self._producers[topic_name]

    def send_index_task(self, doc_id: int, minio_key: str, filename: str) -> str:
        """Dispatch a document indexing task. Returns correlation_id."""
        from app.schemas.task_messages import IndexTaskMessage
        msg = IndexTaskMessage(
            doc_id=doc_id,
            minio_key=minio_key,
            filename=filename,
            max_retries=settings.mq_max_retries,
        )
        producer = self._get_producer(settings.mq_index_topic)
        producer.send(msg.model_dump())
        logger.info(
            f"Produced index task for doc {doc_id} "
            f"(correlation_id={msg.correlation_id})"
        )
        return msg.correlation_id

    def send_delete_task(
        self, doc_id: int, filename: str, minio_key: str
    ) -> str:
        """Dispatch a document deletion task. Returns correlation_id."""
        from app.schemas.task_messages import DeleteTaskMessage
        msg = DeleteTaskMessage(
            doc_id=doc_id,
            filename=filename,
            minio_key=minio_key,
            max_retries=settings.mq_max_retries,
        )
        producer = self._get_producer(settings.mq_delete_topic)
        producer.send(msg.model_dump())
        logger.info(
            f"Produced delete task for doc {doc_id} "
            f"(correlation_id={msg.correlation_id})"
        )
        return msg.correlation_id


def get_mq_producer() -> MQProducerService:
    """Get or create the singleton MQ producer."""
    global _producer_instance
    if _producer_instance is not None:
        return _producer_instance
    with _lock:
        if _producer_instance is not None:
            return _producer_instance
        _producer_instance = MQProducerService()
        return _producer_instance
