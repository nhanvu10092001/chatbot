from .abs_interface.consumer_interface import ConsumerInterface
from .abs_interface.producer_interface import ProducerInterface
from .kafka_producer import FusiKafkaProducer
from .abs_interface.factory_interface import FactoryInterface
import os

class KafkaFactory(FactoryInterface):
    def __init__(self, boostrap_servers) -> None:
        self.boostrap_servers = boostrap_servers
        super().__init__()

    def create_producer(self, queue_name: str, **kwargs) -> ProducerInterface:
        return FusiKafkaProducer(self.boostrap_servers, queue_name, **kwargs)

    def create_consumer(self, queue_name: str, consumer_class):
        return consumer_class(self.boostrap_servers, queue_name)

