from abc import ABC, abstractmethod


class ConsumerInterface(ABC):
    @abstractmethod
    def _process(message, **kwargs):
        """process message"""
        raise NotImplementedError

    @abstractmethod
    def start(self, **kwargs):
        """Get any data from a queue."""
        raise NotImplementedError
