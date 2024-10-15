from abc import ABC, abstractmethod

class FactoryInterface(ABC):
    @abstractmethod
    def create_producer(self, queue_name: str, **kwargs):
        raise NotImplementedError
    def create_consumer(self, queue_name: str, consumer_class, **kwargs):
        raise NotImplementedError 
        