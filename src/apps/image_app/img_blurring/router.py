import asyncio
import json
import time
from datetime import datetime
from io import BytesIO
from uuid import uuid4

from const import (
    BLURRING_CONSUMER_QUEUE,
    FASTAPI_BLUR_WEBHOOK_URL,
    FS_BUCKET,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
)
from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from misc import db, mq_factory, redis_client, s3_client

from ._utils import get_redis_result
from .api_models import ImageBlurInput
from logs import logger
router = APIRouter(prefix="/img_blur", tags=["BLURRING"])
# Constants
producer = mq_factory.create_producer(queue_name=BLURRING_CONSUMER_QUEUE)


# Route to send image ID to message queue for processing
@router.post("/image_blur/")
async def send_image_for_processing(
    img_blur_inp: ImageBlurInput, background_tasks: BackgroundTasks
):
    
    """
    Send image ID to message queue for processing.

    Args:
    - img_blur_inp (ImageBlurInput): The input to the API with image ID and sync flag
    - background_tasks (BackgroundTasks): The background tasks object

    Returns:
    - JSONResponse: The response with status code 200 or 404

    Raises:
    - HTTPException: If the image ID is not found in the database
    """
    # Fetch the image metadata from MongoDB
    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": img_blur_inp.image_id}
    )
    logger.info("Blurring Image ID: %s", img_blur_inp.image_id)
    # Generate a unique request ID from image ID and time
    request_id = f"{str(uuid4())}-{time.time()}"
    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": img_blur_inp.image_id}
    )
    # Generate a unique request ID from image ID and time
    request_id = f"{str(uuid4())}-{time.time()}"

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Send message to Kafka with the image_id and original S3 path
    s3_path = image_metadata["s3_path"]
    payload = {
        "s3_path": s3_path,
        "image_id": img_blur_inp.image_id,
        "request_id": request_id,
    }
    if img_blur_inp.syn:
        # add webhook
        payload["webhook"] = FASTAPI_BLUR_WEBHOOK_URL
    producer.send(value=payload) 

    logger.info("Image was sent for processing")
    if img_blur_inp.syn:
        # Wait for the result for up to 60 seconds
        for _ in range(60):
            logger.info(f"Waiting for response from Redis with request_id: {request_id}")
            res = await get_redis_result(request_id)
            if res:
                return res
            await asyncio.sleep(1)
        raise HTTPException(detail="Processed image not found", status_code=400)
        pass
    else:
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
    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one({"image_id": image_id})

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Ensure the image has been processed
    if (
        image_metadata.get("blurred_image", None)
        and image_metadata["blurred_image"].get("status", "") != "processed"
    ):
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    # Get the S3 path of the processed image
    processed_s3_path = image_metadata["blurred_image"].get("s3_blurred_path")

    if not processed_s3_path:
        raise HTTPException(status_code=404, detail="Processed image path not found")

    # Download the processed image from MinIO
    image_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, processed_s3_path, image_stream)
    image_stream.seek(0)

    # Stream the processed image back to the user
    return StreamingResponse(image_stream, media_type="image/jpeg")