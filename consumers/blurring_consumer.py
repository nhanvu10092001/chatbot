import os
from mq import ConsumerInterface
from kafka import KafkaConsumer
import boto3
from PIL import Image
from io import BytesIO
import json
import uuid
from motor.motor_asyncio import AsyncIOMotorClient
from const import (
    BOOTSTRAP_SERVERS,
    BLURRING_CONSUMER_QUEUE,
    FS_ACCESS_KEY,
    FS_ENDPOINT,
    FS_SECRET_KEY,
    FS_BUCKET,
    MONGO_URL,
    IMG_API_COLLECTION_NAME,
)
from consumers.ego_blur import blur_image

# MongoDB configuration
client = AsyncIOMotorClient(MONGO_URL)
db = client[IMG_API_COLLECTION_NAME]  # Database name

s3_client = boto3.client(
    "s3",
    endpoint_url=f"http://{FS_ENDPOINT}",
    aws_access_key_id=FS_ACCESS_KEY,
    aws_secret_access_key=FS_SECRET_KEY,
    config=boto3.session.Config(signature_version="s3v4"),
    # region_name="us-east-1"
)


# Kafka consumer configuration
class BlurringConsumer(ConsumerInterface):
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

    def process(self, **kwargs):
        try:
            for message in self.consumer:
                # Decode and process the message
                data = json.loads(message.value.decode("utf-8"))
                image_id = data["image_id"]
                s3_path = data["s3_path"]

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

                # Update the existing MongoDB document for the image_id
                db.image_upload.update_one(
                    {"image_id": image_id},  # Find the document with this image_id
                    {
                        "$set": {
                            "blurred_image": {
                                "s3_blurred_path": processed_image_path,  # Path of blurred image
                                "status": "processed",  # Set the status to "blurred"
                            }
                        }
                    },
                )
                
        except Exception:
            print("Consumer interrupted")
            # Manually commit the offset after processing the message
            self.consumer.commit()

        finally:
            # Manually commit the offset after processing the message
            self.consumer.commit()
            # Close the consumer connection
            self.consumer.close()


# Function to download image from MinIO
def download_image_from_s3(s3_path):
    image_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, s3_path, image_stream)
    image_stream.seek(0)
    return Image.open(image_stream)


if __name__ == "__main__":
    consumer = BlurringConsumer(BOOTSTRAP_SERVERS, BLURRING_CONSUMER_QUEUE)
    consumer.process()
