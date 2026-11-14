from abc import ABC, abstractmethod
import traceback
from .consumer_interface import ConsumerInterface


class AbstractConsumer(ABC):
    def __init__(self, consumer: ConsumerInterface):
        self.consumer = consumer

    def start(self, **kwargs):
        """
        Starts the consumer and processes messages from the Kafka topic.

        Args:
            **kwargs: Additional keyword arguments to be passed to the process method.

        Returns:
            None

        Raises:
            Exception: If an error occurs during processing.

        Notes:
            This method is abstract and must be implemented by subclasses.

        """
        try:
            while True:
                message = self.consumer.get_message()
                if message is None:
                    continue
                self._process(message, **kwargs)
                try:
                    self.consumer.commit()
                except Exception as commit_err:
                    print(
                        f"Warning: Commit failed for message (possible rebalance timeout or consumer group reassignment): {commit_err}"
                    )

        except Exception as e:
            print(f"Consumer interrupted with fatal error {e}")

        finally:    
            self.consumer.close()

    @abstractmethod
    def _process(self, message, **kwargs):
        """process message"""
        raise NotImplementedError
