"""Document indexing consumer worker."""

import io
import os
import sys
import logging
import signal

# Ensure project packages are importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "BE"))

from mq import create_consumer
from workers.base_worker import BaseWorker
from workers.worker_config import worker_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("workers.index")


class IndexWorker(BaseWorker):
    """Consumes index tasks: fetch file → parse → chunk → embed → store vectors."""

    def __init__(self, consumer):
        super().__init__(consumer, topic_name=worker_settings.mq_index_topic)
        self._services = None

    def _get_services(self):
        """Lazy-init RAG services (heavy, only once per process)."""
        if self._services is None:
            from app.services.registry import _initialize_services

            logger.info("Initializing RAG services for index worker...")
            self._services = _initialize_services()
            logger.info("RAG services initialized.")
        return self._services

    def _get_file_from_minio(self, minio_key: str) -> bytes:
        """Fetch file bytes from MinIO."""
        import boto3
        from botocore.client import Config

        protocol = "https" if worker_settings.minio_secure else "http"
        client = boto3.client(
            "s3",
            endpoint_url=f"{protocol}://{worker_settings.minio_endpoint}",
            aws_access_key_id=worker_settings.minio_access_key,
            aws_secret_access_key=worker_settings.minio_secret_key,
            config=Config(signature_version="s3v4"),
            region_name="us-east-1",
        )
        response = client.get_object(
            Bucket=worker_settings.minio_bucket, Key=minio_key
        )
        return response["Body"].read()

    def execute(self, data: dict) -> dict:
        doc_id = data["doc_id"]
        minio_key = data["minio_key"]
        filename = data["filename"]

        logger.info(f"Indexing document {doc_id} ('{filename}')...")

        # 1. Fetch file from MinIO
        file_bytes = self._get_file_from_minio(minio_key)
        file_stream = io.BytesIO(file_bytes)
        file_stream.name = filename

        # 2. Run indexing pipeline (parse → chunk → embed → store)
        services = self._get_services()
        res = services.indexing_service.index_sync(
            {
                "action": "index",
                "context": file_stream,
                "collection_name": "documents",
            }
        )

        if res.get("status") == "error":
            raise RuntimeError(res.get("error", "Unknown indexing error"))

        chunk_count = res.get("indexed_documents", 0)
        logger.info(
            f"Document {doc_id} ('{filename}') indexed. "
            f"Chunks: {chunk_count}"
        )

        return {"status": "indexed", "chunk_count": chunk_count}


def main():
    logger.info("=== Index Worker Starting ===")
    logger.info(f"MQ Type: {worker_settings.mq_type}")
    logger.info(f"Broker: {worker_settings.mq_broker_url}")
    logger.info(f"Topic: {worker_settings.mq_index_topic}")
    logger.info(f"Group: {worker_settings.mq_consumer_group}")

    os.environ.setdefault("MQ_BROKER_URL", worker_settings.mq_broker_url)
    os.environ.setdefault("GROUP_ID", worker_settings.mq_consumer_group)

    consumer = create_consumer(
        mq_type=worker_settings.mq_type,
        mq_broker_url=worker_settings.mq_broker_url,
        queue_name=worker_settings.mq_index_topic,
    )

    worker = IndexWorker(consumer)

    # Graceful shutdown on SIGTERM/SIGINT
    def shutdown(signum, frame):
        logger.info("Shutdown signal received, stopping worker...")
        consumer.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    logger.info("Index worker is now consuming messages...")
    worker.start()


if __name__ == "__main__":
    main()
