import json
import pika
from mq.abs_interface.producer_interface import ProducerInterface


class FusiRabbitProducer(ProducerInterface):
    """
    Simple RabbitMQ producer that publishes JSON-serializable payloads to a queue.
    """

    def __init__(self, amqp_url: str, queue_name: str, durable: bool = True, **kwargs):
        self.amqp_url = amqp_url
        self.queue_name = queue_name
        self.durable = durable
        self.connection = None
        self.channel = None

    def _ensure_connection(self):
        if self.connection and self.connection.is_open:
            return
        parameters = pika.URLParameters(self.amqp_url)
        self.connection = pika.BlockingConnection(parameters)
        self.channel = self.connection.channel()
        # Ensure the queue exists before publishing
        self.channel.queue_declare(queue=self.queue_name, durable=self.durable)

    def send(self, value, **kwargs):
        self._ensure_connection()
        body = value
        if not isinstance(value, (bytes, bytearray)):
            body = json.dumps(value).encode("utf-8")
        properties = pika.BasicProperties(delivery_mode=2 if self.durable else 1)
        self.channel.basic_publish(
            exchange="",
            routing_key=self.queue_name,
            body=body,
            properties=properties,
        )
