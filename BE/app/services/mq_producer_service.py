"""Message Queue producer service for dispatching background tasks (UUIDv7 file_id)."""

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
        os.environ.setdefault("MQ_BROKER_URL", settings.mq_broker_url)
        from mq import create_factory
        self.factory = create_factory(settings.mq_type)
        self._producers = {}

    def _get_producer(self, topic_name: str):
        if topic_name not in self._producers:
            self._producers[topic_name] = self.factory.create_producer(topic_name)
        return self._producers[topic_name]

    def send_index_task(
        self,
        doc_id: str,
        minio_key: str,
        filename: str,
        file_type: str = "document",
        mime_type: str = "application/octet-stream",
        llm_config: Optional[dict] = None,
        parsing_strategy: Optional[str] = None,
    ) -> str:
        """Dispatch a file/image indexing task (by UUIDv7 doc_id). Returns correlation_id."""
        from app.schemas.task_messages import IndexTaskMessage
        msg = IndexTaskMessage(
            doc_id=str(doc_id),
            file_type=file_type,
            mime_type=mime_type,
            minio_key=minio_key,
            filename=filename,
            llm_config=llm_config,
            parsing_strategy=parsing_strategy,
            max_retries=settings.mq_max_retries,
        )
        producer = self._get_producer(settings.mq_index_topic)
        producer.send(msg.model_dump())
        logger.info(
            f"Produced index task for file {doc_id} (type={file_type}, "
            f"strategy={parsing_strategy}, correlation_id={msg.correlation_id})"
        )
        return msg.correlation_id

    def send_delete_task(
        self,
        doc_id: str,
        filename: str,
        minio_key: str,
        file_type: str = "document",
        thumbnail_key: Optional[str] = None,
    ) -> str:
        """Dispatch a file/image deletion task (by UUIDv7 doc_id). Returns correlation_id."""
        from app.schemas.task_messages import DeleteTaskMessage
        msg = DeleteTaskMessage(
            doc_id=str(doc_id),
            file_type=file_type,
            filename=filename,
            minio_key=minio_key,
            thumbnail_key=thumbnail_key,
            max_retries=settings.mq_max_retries,
        )
        producer = self._get_producer(settings.mq_delete_topic)
        producer.send(msg.model_dump())
        logger.info(
            f"Produced delete task for file {doc_id} "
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
