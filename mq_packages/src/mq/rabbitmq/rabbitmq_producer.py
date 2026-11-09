import json
import logging
import pika
from mq.abs_interface.producer_interface import ProducerInterface

logger = logging.getLogger("mq.rabbitmq.producer")


class FusiRabbitProducer(ProducerInterface):
    """
    RabbitMQ producer that publishes messages to a queue using pika.
    """

    def __init__(self, amqp_url: str, queue_name: str, **kwargs):
        self.amqp_url = amqp_url
        self.queue_name = queue_name
        self.connection = None
        self.channel = None

    def _ensure_connection(self):
        if self.connection is None or self.connection.is_closed:
            parameters = pika.URLParameters(self.amqp_url)
            self.connection = pika.BlockingConnection(parameters)
            self.channel = self.connection.channel()
            self.channel.queue_declare(queue=self.queue_name, durable=True)

    def send(self, value, **kwargs):
        self._ensure_connection()
        payload = value
        if not isinstance(payload, (bytes, bytearray)):
            payload = json.dumps(payload).encode("utf-8")

        target_queue = kwargs.get("queue_name", self.queue_name)
        if target_queue != self.queue_name:
            self.channel.queue_declare(queue=target_queue, durable=True)

        self.channel.basic_publish(
            exchange="",
            routing_key=target_queue,
            body=payload,
            properties=pika.BasicProperties(
                delivery_mode=pika.DeliveryMode.Persistent,
                content_type="application/json",
            ),
        )

    def close(self):
        try:
            if self.connection and not self.connection.is_closed:
                self.connection.close()
        except Exception as e:
            logger.debug(f"Error closing RabbitMQ producer connection: {e}")
