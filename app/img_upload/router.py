from fastapi import APIRouter, File, UploadFile
import os
import uuid
import shutil
import boto3
from botocore.client import Config
router = APIRouter()
from ..message_queue.kafka_factory import KafkaFactory
UPLOAD_FOLDER = "uploads/"
KAFKA_TOPIC = "image_topic"
bootstrap_servers = "localhost:29092,localhost:39092,localhost:49092"
minio_endpoint = "localhost:9000"
minio_access_key = ""
minio_secret_key = ""
minio_bucket = "fusi"

factory = KafkaFactory(bootstrap_servers)

# Route upload ảnh
@router.post("/upload_image")
async def upload_image(file: UploadFile = File(...)):
    

    image_id = str(uuid.uuid4())
    save_path = os.path.join(UPLOAD_FOLDER, f"{image_id}_{file.filename}")
    s3_client = boto3.client(
    's3',
    endpoint_url=f"http://{minio_endpoint}",  # Change to https if using SSL
    aws_access_key_id=minio_access_key,
    aws_secret_access_key=minio_secret_key,
    config=Config(signature_version='s3v4'),
    # region_name=os.getenv("MINIO_REGION", "us-east-1")  # Set a default region
)
    metadata = {
        "Content-Type": "image/jpeg",  # Specify content type
        "description": "This is a sample image uploaded with metadata"
    }
    s3_path = "img_blur_1/" + f"{image_id}"
    s3_client.upload_fileobj(file.file, minio_bucket, s3_path, ExtraArgs={"Metadata": metadata})
    
    # Gửi thông điệp đến Kafka (đính kèm ID ảnh)
    producer = factory.create_producer(queue_name="img_upload")
    producer.send(value={"s3_path": s3_path,
                         "image_id": image_id})
    
    return {"status": "Image uploaded", "image_id": image_id}
