from abc import ABC, abstractmethod
from .producer_interface import ProducerInterface
from .consumer_interface import ConsumerInterface

class FactoryInterface(ABC):
    @abstractmethod
    def create_producer(self, queue_name: str, **kwargs) -> ProducerInterface:
        """Create a producer for sending messages to a queue.

        Args:
            queue_name (str): The name of the queue to produce messages to.
            **kwargs: Additional keyword arguments for customization.

        Returns:
            ProducerInterface: An instance of the producer interface.

        Raises:
            NotImplementedError: This method must be implemented by subclasses.
        """
        raise NotImplementedError

    def create_consumer(
        self, queue_name: str, consumer_class, **kwargs
    ) -> ConsumerInterface:
        """
        Create a consumer for receiving messages from a queue.

        Args:
            queue_name (str): The name of the queue to consume messages from.
            consumer_class: The class to instantiate the consumer.
            **kwargs: Additional keyword arguments for customization.

        Returns:
            ConsumerInterface: An instance of the consumer interface.

        Raises:
            NotImplementedError: This method must be implemented by subclasses.
        """
        raise NotImplementedError 
