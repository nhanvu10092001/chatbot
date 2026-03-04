from mq.abs_interface.consumer_interface import ConsumerInterface
from kafka import KafkaConsumer


class FusiKafkaConsumer(ConsumerInterface):
    def __init__(
        self,
        boostrap_servers: str,
        queue_name: str,
        group_id: str,
    ):
        self.boostrap_servers = boostrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
                self.queue_name,
                bootstrap_servers= self.boostrap_servers,
                enable_auto_commit=False,
                auto_offset_reset="earliest",
                group_id=group_id,
                max_poll_interval_ms=600000,    # 10 min — allow slow processing (blur, OCR)
                session_timeout_ms=60000,       # 60s heartbeat timeout
                consumer_timeout_ms=1000,       # 1s poll timeout so get_message() doesn't block forever
        )

    def get_message(self):
        message = next(self.consumer, None)
        return message            

    def commit(self):
        self.consumer.commit()

    def close(self):
        self.consumer.close()