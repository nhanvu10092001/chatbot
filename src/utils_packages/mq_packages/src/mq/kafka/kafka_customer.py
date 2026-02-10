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
        )

    def get_message(self):
        message = next(self.consumer, None)
        return message            

    def commit(self):
        self.consumer.commit()

    def close(self):
        self.consumer.close()