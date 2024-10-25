from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse
import uuid
import boto3
from botocore.client import Config
from mq import create_factory
import os
router = APIRouter(prefix="/io", tags=["IO"])
from const import (
    MQ_TYPE,
    FS_ACCESS_KEY,
    FS_ENDPOINT,
    FS_SECRET_KEY,
    FS_BUCKET,
    S3_ROOT_PATH,
    UPLOAD_CONSUMER_QUEUE
)

factory = create_factory(MQ_TYPE)


# Route upload ảnh
@router.post("/upload_image")
async def upload_image(file: UploadFile = File(...)):
    image_id = str(uuid.uuid4())
    s3_client = boto3.client(
        "s3",
        endpoint_url=f"http://{FS_ENDPOINT}",  # Change to https if using SSL
        aws_access_key_id=FS_ACCESS_KEY,
        aws_secret_access_key=FS_SECRET_KEY,
        config=Config(signature_version="s3v4"),
        # region_name=os.getenv("MINIO_REGION", "us-east-1")  # Set a default region
    )
    metadata = {
        "Content-Type": "image/jpeg",  # Specify content type
        "description": "This is a sample image uploaded with metadata",
    }
    s3_path = S3_ROOT_PATH + f"/{image_id}"
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
    )

    # Gửi thông điệp đến Kafka (đính kèm ID ảnh)
    producer = factory.create_producer(queue_name= UPLOAD_CONSUMER_QUEUE)
    producer.send(value={"s3_path": s3_path, "image_id": image_id})

    return JSONResponse(content={"image_id": image_id}, status_code=200)
