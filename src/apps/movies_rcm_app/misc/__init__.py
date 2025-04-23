from .redis import redis_client
from .db import movies_db
from .file_storage import s3_client
from .app_mq import factory as mq_factory

__all__ = ["redis_client", "movies_db", "s3_client", "mq_factory"]
