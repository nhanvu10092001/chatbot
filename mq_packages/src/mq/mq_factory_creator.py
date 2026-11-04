import os
from .kafka.kafka_factory import KafkaFactory
from .rabbitmq.rabbitmq_factory import RabbitMQFactory
from .redis.redis_factory import RedisFactory
from .abs_interface.factory_interface import FactoryInterface


def create_factory(factory_name: str) -> FactoryInterface:
    """
    Create a factory instance based on the given name and parameters.

    Args:
        factory_name (str): The name of the factory to create.
        init_param (dict): The parameters to initialize the factory with.

    Returns:
        A factory instance.

    Raises:
        Exception: If no factory with the given name is found.
    """
    factory = None
    if factory_name == "kafka":
        boostrap_servers = os.getenv("MQ_BROKER_URL")
        factory = KafkaFactory(boostrap_servers=boostrap_servers)
    elif factory_name == "rabbitmq":
        amqp_url = os.getenv("MQ_BROKER_URL")
        factory = RabbitMQFactory(amqp_url=amqp_url)
    elif factory_name == "redis":
        redis_url = os.getenv("MQ_BROKER_URL")
        factory = RedisFactory(redis_url=redis_url)
    else:
        raise Exception("Factory not found")
    return factory
