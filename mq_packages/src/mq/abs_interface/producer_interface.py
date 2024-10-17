from abc import ABC, abstractmethod
class ProducerInterface(ABC):
    @abstractmethod
    def send(self, queue_name, value, **kwargs):
        """Send any data to a queue."""
        raise NotImplementedError