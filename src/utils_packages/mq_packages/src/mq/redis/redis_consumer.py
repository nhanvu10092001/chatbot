import redis
from mq.abs_interface.consumer_interface import ConsumerInterface


class RedisMessage:
    """Lightweight message wrapper to mirror Kafka/RabbitMQ .value access."""

    def __init__(self, value, stream, message_id):
        self.value = value
        self.stream = stream
        self.message_id = message_id


class FusiRedisConsumer(ConsumerInterface):
    """
    Redis Streams consumer that works with AbstractConsumer.start().
    Uses consumer groups so commit() performs an XACK on the last message id.
    """

    def __init__(
        self,
        redis_url: str,
        stream_name: str,
        group_name: str,
        consumer_name: str,
        block_ms: int = 1000,
        count: int = 1,
    ):
        self.redis_url = redis_url
        self.stream_name = stream_name
        self.group_name = group_name
        self.consumer_name = consumer_name
        self.block_ms = block_ms
        self.count = count
        self.client = redis.from_url(self.redis_url)
        self._last_message_id = None
        self._ensure_group()

    def _ensure_group(self):
        try:
            self.client.xgroup_create(
                name=self.stream_name, groupname=self.group_name, id="$", mkstream=True
            )
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def _format_message(self, message_id, fields):
        """
        Normalize Redis stream entry to align with .value expectation.
        Picks the field named 'value' (bytes) if present, otherwise first value.
        """
        if not fields:
            payload = None
        elif b"value" in fields:
            payload = fields[b"value"]
        elif "value" in fields:
            payload = fields["value"]
        else:
            payload = next(iter(fields.values()))
        return RedisMessage(value=payload, stream=self.stream_name, message_id=message_id)

    def get_message(self):
        response = self.client.xreadgroup(
            groupname=self.group_name,
            consumername=self.consumer_name,
            streams={self.stream_name: ">"},
            count=self.count,
            block=self.block_ms,
        )
        if not response:
            return None
        # Take the first message from the stream
        _, messages = response[0]
        if not messages:
            return None
        message_id, fields = messages[0]
        self._last_message_id = message_id
        return self._format_message(message_id, fields)

    def commit(self):
        if self._last_message_id is None:
            return
        self.client.xack(self.stream_name, self.group_name, self._last_message_id)
        self._last_message_id = None

    def close(self):
        try:
            self.client.close()
        except Exception:
            pass
