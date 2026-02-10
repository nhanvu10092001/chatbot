import json
import redis
from mq.abs_interface.producer_interface import ProducerInterface


class FusiRedisProducer(ProducerInterface):
    """
    Simple Redis Streams producer. Publishes JSON-serializable payloads under the 'value' field.
    """

    def __init__(self, redis_url: str, stream_name: str, maxlen: int | None = None, approximate: bool = True, **kwargs):
        self.redis_url = redis_url
        self.stream_name = stream_name
        self.maxlen = maxlen
        self.approximate = approximate
        self.client = redis.from_url(self.redis_url)

    def send(self, value, **kwargs):
        payload = value
        if not isinstance(value, (bytes, bytearray)):
            payload = json.dumps(value).encode("utf-8")
        self.client.xadd(
            name=self.stream_name,
            fields={"value": payload},
            maxlen=self.maxlen,
            approximate=self.approximate,
        )
