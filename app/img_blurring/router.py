from io import BytesIO
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient
from mq.mq_factory_creator import create_factory
from botocore.client import Config
import boto3
from .api_models import ImageBlurInput

router = APIRouter()
from ..const import (
    MQ_TYPE,
    FS_ACCESS_KEY,
    FS_ENDPOINT,
    FS_SECRET_KEY,
    FS_BUCKET,
    MONGO_URL,
    IMG_API_COLLECTION_NAME,
)

factory = create_factory(MQ_TYPE)
client = AsyncIOMotorClient(MONGO_URL)
db = client[IMG_API_COLLECTION_NAME]  # Database name


# Route to send image ID to message queue for processing
@router.post("/image_blur/")
async def send_image_for_processing(img_blur_inp: ImageBlurInput):
    """
    This function sends the image ID to a message queue for processing.
    It fetches the image metadata from MongoDB based on the provided image ID.
    If the image ID is not found in the database, it raises an HTTPException with status code 404.
    The function then sends a message to Kafka with the image ID and the original S3 path.
    Once the message is sent, it returns a JSONResponse with the message "Image was sent for processing" and status code 200.
    """
    # Fetch the image metadata from MongoDB
    image_metadata = await db["image_upload"].find_one({"image_id": img_blur_inp.image_id})

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Send message to Kafka with the image_id and original S3 path
    s3_path = image_metadata["s3_path"]
    producer = factory.create_producer(queue_name="img_blur")
    producer.send(value={"s3_path": s3_path, "image_id": img_blur_inp.image_id})

    return JSONResponse(content="Image was sent for processing", status_code=200)


@router.get("/get_blur_image/{image_id}")
async def get_processed_image(image_id: str):
    """
    Get a processed image by its ID.

    Args:
    - image_id: The ID of the image to retrieve.

    Returns:
    - A StreamingResponse containing the processed image as a JPEG.

    Raises:
    - HTTPException: If the image ID is not found, or if the image has not been processed yet.
    """
    # Fetch the image metadata from MongoDB
    image_metadata = await db["image_upload"].find_one({"image_id": image_id})

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Ensure the image has been processed
    if image_metadata.get("blurred_image", None) and image_metadata["blurred_image"].get("status", "") != "processed":
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    # Get the S3 path of the processed image
    processed_s3_path = image_metadata["blurred_image"].get("s3_blurred_path")

    if not processed_s3_path:
        raise HTTPException(status_code=404, detail="Processed image path not found")

    # Download the processed image from MinIO
    image_stream = BytesIO()
    s3_client = boto3.client(
        "s3",
        endpoint_url=f"http://{FS_ENDPOINT}",  # Change to https if using SSL
        aws_access_key_id=FS_ACCESS_KEY,
        aws_secret_access_key=FS_SECRET_KEY,
        config=Config(signature_version="s3v4"),
        # region_name=os.getenv("MINIO_REGION", "us-east-1")  # Set a default region
    )
    s3_client.download_fileobj(FS_BUCKET, processed_s3_path, image_stream)
    image_stream.seek(0)

    # Stream the processed image back to the user
    return StreamingResponse(image_stream, media_type="image/jpeg")
