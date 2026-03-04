import json
from mq import AbstractConsumer
from mq import create_consumer
from const import (
    MQ_BROKER_URL,
    IMG_UPLOAD_CONSUMER_QUEUE,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    MQ_TYPE,
)
from misc import  mongo_db
from logs import logger

class UploadConsumer(AbstractConsumer):
    def __init__(self, mq_broker_url, queue_name):
        self.mq_broker_url = mq_broker_url
        self.queue_name = queue_name
        self.consumer = create_consumer(mq_type=MQ_TYPE, mq_broker_url=mq_broker_url, queue_name=self.queue_name)
        super().__init__(self.consumer)

    def _process(self, message, **kwargs):
        # Process the message (print the message content)
        data = json.loads(message.value.decode("utf-8"))
        image_id = data["image_id"]
        s3_path = data["s3_path"]
        logger.info(f"Received message with image_id: {image_id}")
        mongo_db[IMG_API_DB_UPLOAD_COLLECTION_NAME].insert_one({"image_id": image_id, "s3_path": s3_path})
        logger.info(f"Saved image_id: {image_id} with s3_path: {s3_path} to MongoDB collection: {IMG_API_DB_UPLOAD_COLLECTION_NAME}")
        logger.info("Processed message with image_id: %s", image_id)
        # Manually commit the offset after processing the message
        self.consumer.commit()


if __name__ == "__main__":
    consumer = UploadConsumer(MQ_BROKER_URL, IMG_UPLOAD_CONSUMER_QUEUE)
    logger.info("Consumer starting...")
    consumer.start()
