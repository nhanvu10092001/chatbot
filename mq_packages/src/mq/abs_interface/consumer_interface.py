from abc import ABC, abstractmethod


class ConsumerInterface(ABC):
    
    @abstractmethod
    def get_message(self):
        """Start consuming messages"""
        raise NotImplementedError

    @abstractmethod
    def commit(self):
        """Commit the current offset"""
        raise NotImplementedError
    
    @abstractmethod
    def close(self):
        """Close the consumer connection"""
        raise NotImplementedError