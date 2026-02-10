import pika
from mq.abs_interface.consumer_interface import ConsumerInterface

class RabbitMessage:
    """Lightweight message wrapper to align with KafkaConsumer's interface."""

    def __init__(self, body):
        self.value = body


class FusiRabbitConsumer(ConsumerInterface):
    """
    Iterator-style RabbitMQ consumer compatible with AbstractConsumer.start().
    Tracks the last delivery tag to acknowledge on commit().
    """

    def __init__(
        self,
        amqp_url: str,
        queue_name: str,
    ):
        self.amqp_url = amqp_url
        self.queue_name = queue_name
        self.durable = True
        self.prefetch_count = 1
        parameters = pika.URLParameters(amqp_url)
        self.connection = pika.BlockingConnection(parameters)
        self.channel = self.connection.channel()
        self.channel.queue_declare(queue=self.queue_name, durable=self.durable)
        self.channel.basic_qos(prefetch_count=self.prefetch_count)
        self._last_delivery_tag = None


    def get_message(self):
        for method_frame, properties, body in self.channel.consume(
            queue=self.queue_name, inactivity_timeout=1
        ):
            if method_frame is None:
                continue
            self._last_delivery_tag = method_frame.delivery_tag
            yield RabbitMessage(body)
    
    def commit(self):
        if self._last_delivery_tag is not None:
            self.channel.basic_ack(self._last_delivery_tag)
            self._last_delivery_tag = None

    def close(self):
        try:
            self.channel.cancel()
        except Exception:
            pass
        try:
            self.connection.close()
        except Exception:
            pass
