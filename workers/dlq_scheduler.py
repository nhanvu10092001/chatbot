"""DLQ auto-retry scheduler — periodically re-enqueues failed messages."""

import json
import os
import sys
import time
import logging
import signal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from mq import create_consumer, create_factory
from workers.worker_config import worker_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("workers.dlq_scheduler")

# Flag for graceful shutdown
_running = True


def _drain_dlq_topic(dlq_topic: str, main_topic: str):
    """
    Consume all available messages from a DLQ topic,
    reset their attempt counters, and re-produce to the main topic.
    """
    os.environ.setdefault("MQ_BROKER_URL", worker_settings.mq_broker_url)
    os.environ.setdefault("GROUP_ID", worker_settings.dlq_consumer_group)

    consumer = create_consumer(
        mq_type=worker_settings.mq_type,
        mq_broker_url=worker_settings.mq_broker_url,
        queue_name=dlq_topic,
    )

    factory = create_factory(worker_settings.mq_type)
    producer = factory.create_producer(main_topic)

    requeued = 0
    skipped = 0

    try:
        # Poll for available messages (non-blocking via consumer_timeout_ms=1000)
        while True:
            message = consumer.get_message()
            if message is None:
                break

            try:
                raw = message.value
                if isinstance(raw, (bytes, bytearray)):
                    raw = raw.decode("utf-8")
                data = json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                logger.error(f"Skipping malformed DLQ message: {e}")
                consumer.commit()
                skipped += 1
                continue

            dlq_retry_count = data.get("dlq_retry_count", 0) + 1

            if dlq_retry_count > worker_settings.dlq_max_retries:
                logger.warning(
                    f"DLQ message for doc_id={data.get('doc_id')} "
                    f"exceeded max DLQ retries ({worker_settings.dlq_max_retries}), "
                    f"permanently dropping."
                )
                consumer.commit()
                skipped += 1
                continue

            # Reset attempt counter and tag DLQ retry
            data["attempt"] = 1
            data["dlq_retry_count"] = dlq_retry_count
            # Clean DLQ metadata
            data.pop("dlq_error", None)
            data.pop("dlq_timestamp", None)

            producer.send(data)
            consumer.commit()
            requeued += 1

            logger.info(
                f"Re-enqueued doc_id={data.get('doc_id')} from "
                f"'{dlq_topic}' → '{main_topic}' "
                f"(dlq_retry={dlq_retry_count})"
            )

    except Exception as e:
        logger.error(f"Error draining DLQ '{dlq_topic}': {e}", exc_info=True)
    finally:
        consumer.close()

    return requeued, skipped


def main():
    global _running

    interval = worker_settings.dlq_retry_interval
    logger.info("=== DLQ Retry Scheduler Starting ===")
    logger.info(f"Retry interval: {interval}s")
    logger.info(f"Max DLQ retries: {worker_settings.dlq_max_retries}")

    dlq_pairs = [
        (f"{worker_settings.mq_index_topic}.dlq", worker_settings.mq_index_topic),
        (f"{worker_settings.mq_delete_topic}.dlq", worker_settings.mq_delete_topic),
    ]

    def shutdown(signum, frame):
        global _running
        logger.info("Shutdown signal received.")
        _running = False

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    while _running:
        for dlq_topic, main_topic in dlq_pairs:
            if not _running:
                break
            logger.info(f"Checking DLQ '{dlq_topic}'...")
            requeued, skipped = _drain_dlq_topic(dlq_topic, main_topic)
            if requeued or skipped:
                logger.info(
                    f"DLQ '{dlq_topic}': requeued={requeued}, skipped={skipped}"
                )
            else:
                logger.debug(f"DLQ '{dlq_topic}': empty")

        # Sleep in small increments for responsive shutdown
        for _ in range(interval):
            if not _running:
                break
            time.sleep(1)

    logger.info("DLQ Scheduler stopped.")


if __name__ == "__main__":
    main()
