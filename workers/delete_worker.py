"""Document deletion consumer worker."""

import os
import sys
import logging
import signal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "BE"))

from mq import create_consumer
from workers.base_worker import BaseWorker
from workers.worker_config import worker_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("workers.delete")


class DeleteWorker(BaseWorker):
    """Consumes delete tasks: remove vectors → remove from MinIO."""

    def __init__(self, consumer):
        super().__init__(consumer, topic_name=worker_settings.mq_delete_topic)
        self._services = None

    def _get_services(self):
        if self._services is None:
            from app.services.registry import _initialize_services

            logger.info("Initializing RAG services for delete worker...")
            self._services = _initialize_services()
            logger.info("RAG services initialized.")
        return self._services

    def _delete_from_minio(self, minio_key: str):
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
        client.delete_object(
            Bucket=worker_settings.minio_bucket, Key=minio_key
        )

    def execute(self, data: dict) -> dict:
        doc_id = data["doc_id"]
        filename = data["filename"]
        minio_key = data["minio_key"]

        logger.info(f"Deleting document {doc_id} ('{filename}')...")

        # 1. Delete vectors from PGVector
        try:
            services = self._get_services()
            services.deletion_service.delete_sync(
                {
                    "action": "delete",
                    "collection_name": "documents",
                    "unique_filename": filename,
                }
            )
            logger.info(f"Vectors deleted for doc {doc_id}.")
        except Exception as e:
            logger.warning(f"Failed to delete vectors for doc {doc_id}: {e}")

        # 2. Delete file from MinIO
        try:
            self._delete_from_minio(minio_key)
            logger.info(f"File deleted from MinIO for doc {doc_id}.")
        except Exception as e:
            logger.warning(
                f"Failed to delete from MinIO for doc {doc_id}: {e}"
            )

        return {"status": "deleted"}


def main():
    logger.info("=== Delete Worker Starting ===")
    logger.info(f"MQ Type: {worker_settings.mq_type}")
    logger.info(f"Broker: {worker_settings.mq_broker_url}")
    logger.info(f"Topic: {worker_settings.mq_delete_topic}")

    os.environ.setdefault("MQ_BROKER_URL", worker_settings.mq_broker_url)
    os.environ.setdefault("GROUP_ID", worker_settings.mq_consumer_group)

    consumer = create_consumer(
        mq_type=worker_settings.mq_type,
        mq_broker_url=worker_settings.mq_broker_url,
        queue_name=worker_settings.mq_delete_topic,
    )

    worker = DeleteWorker(consumer)

    def shutdown(signum, frame):
        logger.info("Shutdown signal received, stopping worker...")
        consumer.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    logger.info("Delete worker is now consuming messages...")
    worker.start()


if __name__ == "__main__":
    main()
