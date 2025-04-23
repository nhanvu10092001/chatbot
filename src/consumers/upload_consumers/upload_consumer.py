import os
from kafka import KafkaConsumer
import json
from motor.motor_asyncio import AsyncIOMotorClient
from mq import AbstractConsumer
from const import (
    MONGO_URL,
    IMG_API_DB_NAME,
    BOOTSTRAP_SERVERS,
    UPLOAD_CONSUMER_QUEUE,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
)

client = AsyncIOMotorClient(MONGO_URL)
db = client[IMG_API_DB_NAME]  # Database name


class UploadConsumer(AbstractConsumer):
    def __init__(self, boostrap_servers, queue_name):
        self.boostrap_servers = boostrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
            queue_name,
            bootstrap_servers=boostrap_servers,
            enable_auto_commit=False,  # Disable auto commit to manually control when offsets are committed
            auto_offset_reset="earliest",
            group_id="db-consumer-group",
        )

    def _process(self, message, **kwargs):
        # Process the message (print the message content)
        data = json.loads(message.value.decode("utf-8"))
        image_id = data["image_id"]
        s3_path = data["s3_path"]
        print(f"Received message: {s3_path}, {image_id}")
        db[IMG_API_DB_UPLOAD_COLLECTION_NAME].insert_one({"image_id": image_id, "s3_path": s3_path})
        # Manually commit the offset after processing the message
        self.consumer.commit()


if __name__ == "__main__":
    consumer = UploadConsumer(BOOTSTRAP_SERVERS, UPLOAD_CONSUMER_QUEUE)
    consumer.start()
