import os
from .abs_interface.consumer_interface import ConsumerInterface


def create_consumer(mq_type: str, mq_broker_url: str, queue_name: str, **kwargs) -> ConsumerInterface:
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
    consumer = None
    if mq_type == "kafka":
        from .kafka.kafka_customer import FusiKafkaConsumer
        boostrap_servers = mq_broker_url
        group_id = kwargs.pop("group_id", os.getenv("GROUP_ID", "default-group"))
        consumer = FusiKafkaConsumer(
            boostrap_servers=boostrap_servers,
            queue_name=queue_name,
            group_id=group_id,
            **kwargs,
        )
    
    elif mq_type == "rabbitmq":
        from .rabbitmq.rabbitmq_consumer import FusiRabbitConsumer
        amqp_url = mq_broker_url
        consumer = FusiRabbitConsumer(amqp_url=amqp_url, queue_name=queue_name)

    elif mq_type == "redis":
        from .redis.redis_consumer import FusiRedisConsumer
        redis_url = mq_broker_url
        group_name = os.getenv("GROUP_ID", "default-group")
        consumer_name = os.getenv("REDIS_CONSUMER_NAME")
        consumer = FusiRedisConsumer(
            redis_url=redis_url,
            stream_name=queue_name,
            group_name=group_name,
            consumer_name=consumer_name,
        )
    
    else:
        raise Exception("Factory not found")
    return consumer
