from mq import AbstractConsumer
from kafka import KafkaConsumer
from PIL import Image
from io import BytesIO
import json
from const import (
    BOOTSTRAP_SERVERS,
    BLURRING_CONSUMER_QUEUE,
    FS_BUCKET,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
)
from misc import s3_client, mongo_db
import requests
from ego_blur import blur_image
from logs import logger


# Kafka consumer configuration
class BlurringConsumer(AbstractConsumer):
    def __init__(self, bootstrap_servers, queue_name):
        self.bootstrap_servers = bootstrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
            queue_name,
            bootstrap_servers=bootstrap_servers,
            enable_auto_commit=False,  # Disable auto commit to manually control when offsets are committed
            auto_offset_reset="earliest",
            group_id="my-consumer-group",
        )

    def _process(self, message, **kwargs):
        # Decode and process the message
        data = json.loads(message.value.decode("utf-8"))
        image_id = data["image_id"]
        s3_path = data["s3_path"]
        request_id = data["request_id"]
        webhook = data.get("webhook", None)
        logger.info(f"Received message with image_id: {image_id}")

        # Download the original image from S3
        original_image = download_image_from_s3(s3_path)

        # Process the image by applying the blur
        processed_image = blur_image(original_image)
        # Define the path for the processed image in MinIO, using the same image_id
        processed_image_path = f"blur_processed/{image_id}.jpeg"
        # Save the processed image to a stream to upload to MinIO
        processed_image_stream = BytesIO()
        processed_image.save(processed_image_stream, format="JPEG")
        processed_image_stream.seek(0)

        # Metadata for the processed image
        metadata = {
            "Content-Type": "image/jpeg",
            "description": "This is the blurred image",
        }

        # Upload the processed image to MinIO
        s3_client.upload_fileobj(
            processed_image_stream,
            FS_BUCKET,
            processed_image_path,
            ExtraArgs={"Metadata": metadata},
        )
        logger.info(f"Processed image uploaded to MinIO: {processed_image_path}")

        
        # Update the existing MongoDB document for the image_id
        mongo_db[IMG_API_DB_UPLOAD_COLLECTION_NAME].update_one(
            {"image_id": image_id},  # Find the document with this image_id
            {
                "$set": {
                    "blurred_image": {
                        "s3_blurred_path": processed_image_path,  # Path of blurred image
                        "status": "processed",  # Set the status to "blurred"
                    }
                }
            },
            upsert=True
        )
        logger.info(f"Updated MongoDB document for image_id: {image_id}")

        if webhook:
            response = requests.post(
                webhook,
                json={
                    "request_id": request_id,
                    "result": {"s3_blurred_path": processed_image_path},
                },
            )
            logger.info(f"Sent webhook response: {response.status_code}")


# Function to download image from MinIO
def download_image_from_s3(s3_path):
    image_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, s3_path, image_stream)
    image_stream.seek(0)
    return Image.open(image_stream)


if __name__ == "__main__":
    consumer = BlurringConsumer(BOOTSTRAP_SERVERS, BLURRING_CONSUMER_QUEUE)
    logger.info("Consumer starting...")
    consumer.start()
