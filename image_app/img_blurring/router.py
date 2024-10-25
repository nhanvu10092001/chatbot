import asyncio
from datetime import datetime
import asyncio
from datetime import datetime
from io import BytesIO
import json
import time
from uuid import uuid4
from fastapi import BackgroundTasks
import json
import time
from uuid import uuid4
from fastapi import BackgroundTasks
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from .api_models import ImageBlurInput
from misc.redis import redis_client
from misc.db import db
from misc.file_storage import s3_client
from misc.app_mq import factory
from const import BLURRING_CONSUMER_QUEUE, FS_BUCKET, FASTAPI_BLUR_WEBHOOK_URL, RESULT_EXPIRY_TIME

router = APIRouter()
router = APIRouter()
# Constants
producer = factory.create_producer(queue_name=BLURRING_CONSUMER_QUEUE)

# Route to send image ID to message queue for processing
@router.post("/image_blur/")
async def send_image_for_processing(
    img_blur_inp: ImageBlurInput, background_tasks: BackgroundTasks
):
    """
    This function sends the image ID to a message queue for processing.
    It fetches the image metadata from MongoDB based on the provided image ID.
    If the image ID is not found in the database, it raises an HTTPException with status code 404.
    The function then sends a message to Kafka with the image ID and the original S3 path.
    Once the message is sent, it returns a JSONResponse with the message "Image was sent for processing" and status code 200.
    """
    # Fetch the image metadata from MongoDB
    image_metadata = await db["image_upload"].find_one(
        {"image_id": img_blur_inp.image_id}
    )
    # Generate a unique request ID from image ID and time
    request_id = f"{str(uuid4())}-{time.time()}"
    image_metadata = await db["image_upload"].find_one(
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

    if img_blur_inp.syn:
        # Wait for the result for up to 60 seconds
        for _ in range(60):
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
    image_metadata = await db["image_upload"].find_one({"image_id": image_id})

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


@router.post("/webhook")
async def webhook(data: dict):
    request_id = data.get("request_id")
    result = data.get("result")

    if not request_id or not result:
        raise HTTPException(status_code=400, detail="Invalid data received")

    # Add a timestamp to the result
    timestamp = datetime.utcnow().isoformat()

    # Combine the result with the timestamp
    result_with_timestamp = {"result": result, "timestamp": timestamp}

    # Store result in Redis
    redis_client.set(
        request_id, json.dumps(result_with_timestamp), ex=RESULT_EXPIRY_TIME
    )  # Store for 10 minutes

    return {"status": "success", "request_id": request_id}


async def get_redis_result(request_id):
    result_with_timestamp = redis_client.get(request_id)
    if result_with_timestamp:
        result = json.loads(result_with_timestamp).get("result", None)
        if result:
            img_path = result.get("s3_blurred_path", None)
            # Download the processed image from MinIO
            image_stream = BytesIO()
            s3_client.download_fileobj(FS_BUCKET, img_path, image_stream)
            image_stream.seek(0)

            # Stream the processed image back to the user
            return StreamingResponse(image_stream, media_type="image/jpeg")
    return None


@router.post("/webhook")
async def webhook(data: dict):
    request_id = data.get("request_id")
    result = data.get("result")

    if not request_id or not result:
        raise HTTPException(status_code=400, detail="Invalid data received")

    # Add a timestamp to the result
    timestamp = datetime.utcnow().isoformat()

    # Combine the result with the timestamp
    result_with_timestamp = {"result": result, "timestamp": timestamp}

    # Store result in Redis
    redis_client.set(
        request_id, json.dumps(result_with_timestamp), ex=RESULT_EXPIRY_TIME
    )  # Store for 10 minutes

    return {"status": "success", "request_id": request_id}


async def get_redis_result(request_id):
    result_with_timestamp = redis_client.get(request_id)
    if result_with_timestamp:
        result = json.loads(result_with_timestamp).get("result", None)
        if result:
            img_path = result.get("s3_blurred_path", None)
            # Download the processed image from MinIO
            image_stream = BytesIO()
            s3_client.download_fileobj(FS_BUCKET, img_path, image_stream)
            image_stream.seek(0)

            # Stream the processed image back to the user
            return StreamingResponse(image_stream, media_type="image/jpeg")
    return None
