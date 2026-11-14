import os
from mq.abs_interface.consumer_interface import ConsumerInterface
from kafka import KafkaConsumer


class FusiKafkaConsumer(ConsumerInterface):
    def __init__(
        self,
        boostrap_servers: str,
        queue_name: str,
        group_id: str,
        max_poll_interval_ms: int = None,
        max_poll_records: int = None,
        session_timeout_ms: int = None,
        **kwargs,
    ):
        self.boostrap_servers = boostrap_servers
        self.queue_name = queue_name

        if max_poll_interval_ms is None:
            max_poll_interval_ms = int(
                os.getenv("KAFKA_MAX_POLL_INTERVAL_MS", "1800000")
            )  # 30 min default to accommodate large VLM/OCR documents
        if max_poll_records is None:
            max_poll_records = int(
                os.getenv("KAFKA_MAX_POLL_RECORDS", "1")
            )  # 1 record per poll so timeout applies strictly per document
        if session_timeout_ms is None:
            session_timeout_ms = int(
                os.getenv("KAFKA_SESSION_TIMEOUT_MS", "60000")
            )

        self.consumer = KafkaConsumer(
            self.queue_name,
            bootstrap_servers=self.boostrap_servers,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
            group_id=group_id,
            max_poll_interval_ms=max_poll_interval_ms,
            max_poll_records=max_poll_records,
            session_timeout_ms=session_timeout_ms,
            consumer_timeout_ms=1000,
        )

    def get_message(self):
        message = next(self.consumer, None)
        return message            

    def commit(self):
        self.consumer.commit()

    def close(self):
        self.consumer.close()