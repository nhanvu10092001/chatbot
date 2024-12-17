import os
from .kafka_factory import KafkaFactory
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
        boostrap_servers = os.getenv("BOOTSTRAP_SERVERS", "")
        factory = KafkaFactory(boostrap_servers=boostrap_servers)
    else:
        raise Exception("Factory not found")
    return factory
