from abc import ABC, abstractmethod
class ConsumerInterface(ABC):
    @abstractmethod
    def process(self, **kwargs):
        """Get any data from a queue."""
        raise NotImplementedError