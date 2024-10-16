from fastapi import APIRouter, HTTPException
from pymongo import MongoClient
from botocore.client import Config
from fastapi.responses import StreamingResponse
import boto3
from io import BytesIO
from motor.motor_asyncio import AsyncIOMotorClient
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
# MinIO Configuration
s3_client = boto3.client(
    's3',
    endpoint_url=minio_endpoint,  # Adjust if using SSL (use https)
    aws_access_key_id=minio_access_key,
    aws_secret_access_key=minio_secret_key,
    config=Config(signature_version='s3v4'),
    # region_name="us-east-1"
)

# Route to stream the processed image
@router.get("/get_processed_image/{image_id}")
async def get_processed_image(image_id: str):
    # Fetch the image metadata from MongoDB
    image_metadata = db.find_one({"image_id": image_id})
    
    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")
    
    # Ensure the image has been processed
    if image_metadata.get("status") != "processed":
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    # Get the S3 path of the processed image
    processed_s3_path = image_metadata.get("processed_s3_path")
    
    if not processed_s3_path:
        raise HTTPException(status_code=404, detail="Processed image path not found")

    # Download the processed image from MinIO
    image_stream = BytesIO()
    s3_client.download_fileobj("your-bucket", processed_s3_path, image_stream)
    image_stream.seek(0)

    # Stream the processed image back to the user
    return StreamingResponse(image_stream, media_type="image/jpeg")
