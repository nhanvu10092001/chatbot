from abc import ABC, abstractmethod
import traceback
from .consumer_interface import ConsumerInterface


class AbstractConsumer(ConsumerInterface):
    @abstractmethod
    def _process(message, **kwargs):
        """process message"""
        raise NotImplementedError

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
            for message in self.consumer:
                try:
                    print("Receive a message from Kafka: ", message)
                    self._process(message, **kwargs)
                    print("Done processing message")
                except Exception as e:
                    print(f"Consumer interrupted with error {traceback.format_exc()}")
                finally:
                    # Manually commit the offset after processing the message
                    self.consumer.commit()
        finally:
            # Close the consumer connection
            self.consumer.close()
