import os
from mq.abs_interface.factory_interface import FactoryInterface
from mq.abs_interface.consumer_interface import ConsumerInterface
from mq.abs_interface.producer_interface import ProducerInterface
from .rabbitmq_producer import FusiRabbitProducer
from .rabbitmq_consumer import FusiRabbitConsumer


class RabbitMQFactory(FactoryInterface):
    def __init__(self, amqp_url: str) -> None:
        self.amqp_url = amqp_url
        super().__init__()

    def create_producer(self, queue_name: str, **kwargs) -> ProducerInterface:
        return FusiRabbitProducer(self.amqp_url, queue_name, **kwargs)

    def create_consumer(self, queue_name: str, consumer_class, **kwargs) -> ConsumerInterface:
        return FusiRabbitConsumer(self.amqp_url, queue_name, **kwargs)
