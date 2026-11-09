import logging
import time
import pika
from mq.abs_interface.consumer_interface import ConsumerInterface

logger = logging.getLogger("mq.rabbitmq.consumer")


class RabbitMessage:
    """Lightweight message wrapper to mirror Kafka/Redis .value access."""

    def __init__(self, value, delivery_tag, properties=None):
        self.value = value
        self.delivery_tag = delivery_tag
        self.properties = properties


class FusiRabbitConsumer(ConsumerInterface):
    """
    RabbitMQ consumer that works with AbstractConsumer.start().
    """

    def __init__(
        self,
        amqp_url: str,
        queue_name: str,
        prefetch_count: int = 1,
        poll_interval: float = 0.5,
        **kwargs,
    ):
        self.amqp_url = amqp_url
        self.queue_name = queue_name
        self.prefetch_count = prefetch_count
        self.poll_interval = poll_interval
        self.connection = None
        self.channel = None
        self._last_delivery_tag = None
        self._ensure_connection()

    def _ensure_connection(self):
        if self.connection is None or self.connection.is_closed:
            parameters = pika.URLParameters(self.amqp_url)
            self.connection = pika.BlockingConnection(parameters)
            self.channel = self.connection.channel()
            self.channel.queue_declare(queue=self.queue_name, durable=True)
            self.channel.basic_qos(prefetch_count=self.prefetch_count)

    def get_message(self):
        try:
            self._ensure_connection()
            method_frame, header_frame, body = self.channel.basic_get(
                queue=self.queue_name, auto_ack=False
            )
            if method_frame is None:
                # No message available in queue, sleep briefly so loop doesn't spin CPU
                time.sleep(self.poll_interval)
                return None

            self._last_delivery_tag = method_frame.delivery_tag
            return RabbitMessage(
                value=body,
                delivery_tag=method_frame.delivery_tag,
                properties=header_frame,
            )
        except (pika.exceptions.AMQPConnectionError, pika.exceptions.AMQPChannelError) as e:
            logger.warning(f"RabbitMQ connection lost in get_message, will retry: {e}")
            self.connection = None
            self.channel = None
            time.sleep(self.poll_interval)
            return None

    def commit(self):
        if self._last_delivery_tag is not None and self.channel and not self.channel.is_closed:
            try:
                self.channel.basic_ack(delivery_tag=self._last_delivery_tag)
            except Exception as e:
                logger.error(f"Failed to ack RabbitMQ message: {e}")
            finally:
                self._last_delivery_tag = None

    def close(self):
        try:
            if self.connection and not self.connection.is_closed:
                self.connection.close()
        except Exception as e:
            logger.debug(f"Error closing RabbitMQ consumer connection: {e}")
