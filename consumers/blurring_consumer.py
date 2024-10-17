from app.message_queue.abs_interface.consumer_interface import ConsumerInterface
from kafka import KafkaConsumer
import boto3
from PIL import Image
from io import BytesIO
import json
import uuid
from motor.motor_asyncio import AsyncIOMotorClient

# MongoDB configuration
MONGO_URL = "mongodb://localhost:27017"
COLLECTION_NAME = "img_upload"
client = AsyncIOMotorClient(MONGO_URL)
db = client[COLLECTION_NAME]  # Database name
bootstrap_servers = "localhost:29092,localhost:39092,localhost:49092"
minio_endpoint = "localhost:9000"
minio_access_key = ""
minio_secret_key = ""
minio_bucket = "fusi"
# MinIO client config
s3_client = boto3.client(
    's3',
    endpoint_url=f"http://localhost:9000",
    aws_access_key_id=minio_access_key,
    aws_secret_access_key=minio_secret_key
    config=boto3.session.Config(signature_version='s3v4'),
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
                data = json.loads(message.value.decode('utf-8'))
                image_id = data['image_id']
                s3_path = data['s3_path']

                # Manually commit the offset after processing the message
                self.consumer.commit()
                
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
                    "description": "This is the blurred image"
                }
                
                # Upload the processed image to MinIO
                s3_client.upload_fileobj(
                    processed_image_stream,
                    minio_bucket,
                    processed_image_path,
                    ExtraArgs={"Metadata": metadata}
                )

                # Update the existing MongoDB document for the image_id
                db.image_upload.update_one(
                    {"image_id": image_id},  # Find the document with this image_id
                    {
                        "$set": {
                            "blurred_image": {
                                "s3_blurred_path": processed_image_path,  # Path of blurred image
                                "status": "blurred"  # Set the status to "blurred"
                            }
                        }
                    }
                )

        except KeyboardInterrupt:
            print("Consumer interrupted")

        finally:
            # Close the consumer connection
            self.consumer.close()

# Function to download image from MinIO
def download_image_from_s3(s3_path):
    image_stream = BytesIO()
    s3_client.download_fileobj(minio_bucket, s3_path, image_stream)
    image_stream.seek(0)
    return Image.open(image_stream)

# Function to blur the image
def blur_image(image: Image.Image):
    return image.filter(Image.Filter.BLUR)
