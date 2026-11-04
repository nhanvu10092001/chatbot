import os
from mq.abs_interface.factory_interface import FactoryInterface
from mq.abs_interface.consumer_interface import ConsumerInterface
from mq.abs_interface.producer_interface import ProducerInterface
from .redis_consumer import FusiRedisConsumer
from .redis_producer import FusiRedisProducer


class RedisFactory(FactoryInterface):
    def __init__(self, redis_url: str) -> None:
        self.redis_url = redis_url
        super().__init__()

    def create_producer(self, queue_name: str, **kwargs) -> ProducerInterface:
        return FusiRedisProducer(self.redis_url, queue_name, **kwargs)

    def create_consumer(self, queue_name: str, **kwargs) -> ConsumerInterface:
        group_name = os.getenv("GROUP_ID", "default-group")
        consumer_name = os.getenv("REDIS_CONSUMER_NAME", "redis-consumer")
        return FusiRedisConsumer(
            redis_url=self.redis_url,
            stream_name=queue_name,
            group_name=group_name,
            consumer_name=consumer_name,
            **kwargs,
        )
