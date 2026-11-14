"""Configuration loader for worker processes."""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger("workers.config")

for env_path in [
    Path(__file__).parent.parent / ".env",
    Path(__file__).parent / ".env",
]:
    if env_path.exists():
        load_dotenv(env_path)
        break


class WorkerSettings:
    """Worker process configuration."""

    def __init__(self):
        # MQ (Kafka)
        self.mq_type = os.getenv("MQ_TYPE", "kafka")
        self.mq_broker_url = os.getenv("MQ_BROKER_URL", "kafka:29092")
        self.mq_consumer_group = os.getenv("MQ_CONSUMER_GROUP", "rag-workers")
        self.mq_index_topic = os.getenv("MQ_INDEX_TOPIC", "document.index")
        self.mq_delete_topic = os.getenv("MQ_DELETE_TOPIC", "document.delete")
        self.mq_max_retries = int(os.getenv("MQ_MAX_RETRIES", "3"))
        self.kafka_max_poll_interval_ms = int(
            os.getenv("KAFKA_MAX_POLL_INTERVAL_MS", "1800000")
        )
        self.kafka_max_poll_records = int(os.getenv("KAFKA_MAX_POLL_RECORDS", "1"))
        self.kafka_session_timeout_ms = int(
            os.getenv("KAFKA_SESSION_TIMEOUT_MS", "60000")
        )

        # DLQ Scheduler
        self.dlq_retry_interval = int(
            os.getenv("DLQ_RETRY_INTERVAL_SECONDS", "300")
        )  # 5 minutes
        self.dlq_max_retries = int(os.getenv("DLQ_MAX_RETRIES", "5"))
        self.dlq_consumer_group = os.getenv(
            "DLQ_CONSUMER_GROUP", "dlq-scheduler"
        )

        # Webhook (HMAC-signed)
        self.webhook_base_url = os.getenv(
            "WEBHOOK_BASE_URL", "http://backend:8000"
        )
        self.webhook_secret = os.getenv("WEBHOOK_SECRET", "")
        self.webhook_timeout = int(os.getenv("WEBHOOK_TIMEOUT", "10"))

        # Postgres
        self.pg_host = os.getenv("PG_HOST", "postgres")
        self.pg_port = int(os.getenv("PG_PORT", "5432"))
        self.pg_user = os.getenv("PG_USER", "postgres")
        self.pg_password = os.getenv("PG_PASSWORD", "postgres")
        self.pg_database = os.getenv("PG_DATABASE", "graph_rag_db")

        # MinIO
        self.minio_endpoint = os.getenv("MINIO_ENDPOINT", "minio:9000")
        self.minio_access_key = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
        self.minio_secret_key = os.getenv("MINIO_SECRET_KEY", "minioadmin")
        self.minio_secure = os.getenv("MINIO_SECURE", "false").lower() in (
            "true",
            "1",
        )
        self.minio_bucket = os.getenv("MINIO_BUCKET", "documents")

        # RAG Config path
        self.rag_config_path = os.getenv(
            "RAG_CONFIG_PATH",
            str(Path(__file__).parent.parent / "BE" / "graph_rag_config.yaml"),
        )

        # CLIP & Image Service
        self.clip_service_url = os.getenv(
            "CLIP_SERVICE_URL", "http://clip-service:8084"
        )
        self.image_auto_caption = os.getenv(
            "IMAGE_AUTO_CAPTION", "true"
        ).lower() in ("true", "1", "yes")
        self.image_auto_ocr = os.getenv(
            "IMAGE_AUTO_OCR", "true"
        ).lower() in ("true", "1", "yes")

        # VLM PDF Extraction
        self.vlm_timeout = float(
            os.getenv("VLM_PAGE_TIMEOUT", os.getenv("VLM_TIMEOUT", "90.0"))
        )
        self.vlm_max_concurrency = int(os.getenv("VLM_MAX_CONCURRENCY", "6"))

    def get_database_url(self) -> str:
        return (
            f"postgresql://{self.pg_user}:{self.pg_password}"
            f"@{self.pg_host}:{self.pg_port}/{self.pg_database}"
        )


worker_settings = WorkerSettings()
