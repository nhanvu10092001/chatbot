from fastapi import APIRouter, HTTPException
from app.message_queue.kafka_factory import KafkaFactory
from kafka import KafkaProducer
from motor.motor_asyncio import AsyncIOMotorClient
import json

router = APIRouter()
MONGO_URL = "mongodb://localhost:27017"
COLLECTION_NAME = "img_upload"
client = AsyncIOMotorClient(MONGO_URL)
db = client[COLLECTION_NAME]  # Database name

# MongoDB Configuration

# Kafka Configuration
bootstrap_servers = "localhost:29092,localhost:39092,localhost:49092"
minio_endpoint = "localhost:9000"
minio_access_key = ""
minio_secret_key = ""
minio_bucket = "fusi"

factory = KafkaFactory(bootstrap_servers)


# Route to send image ID to message queue for processing
@router.post("/image_blur/{image_id}")
async def send_image_for_processing(image_id: str):
    # Fetch the image metadata from MongoDB
    image_metadata = db.find_one({"image_id": image_id})
    
    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Send message to Kafka with the image_id and original S3 path
    s3_path = image_metadata["original_s3_path"]
    producer = factory.create_producer(queue_name="img_blur")
    producer.send(value={"s3_path": s3_path,
                         "image_id": image_id})

    return {"status": "Image blurring started", "image_id": image_id}
