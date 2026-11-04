from kafka import KafkaProducer
from mq.abs_interface.producer_interface import ProducerInterface
import json

class FusiKafkaProducer(ProducerInterface):
    def __init__(self, bootstrap_servers, queue_name, **kwargs):
        self.queue_name = queue_name
        self.bootstrap_servers = bootstrap_servers
        self.producer = None

    def send(self, value, **kwargs):
        if not self.producer:
            self.producer = KafkaProducer(
                bootstrap_servers=self.bootstrap_servers,
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),  # For JSON serialization
            )
        self.producer.send(self.queue_name, value=value)
        # self.producer.flush()