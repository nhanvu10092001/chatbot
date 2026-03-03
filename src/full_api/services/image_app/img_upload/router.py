from fastapi import APIRouter, File, UploadFile, Query
from fastapi.responses import JSONResponse
import uuid
from misc import s3_client, mq_factory, db
from const import FS_BUCKET, S3_FILE_ROOT_PATH, UPLOAD_CONSUMER_QUEUE, IMG_API_DB_UPLOAD_COLLECTION_NAME
from logs import logger
import os
router = APIRouter(prefix="/io", tags=["IO"])


@router.post("/upload_file")
async def upload_image(file: UploadFile = File(...)):
    """
    Uploads an image to the S3 bucket, and sends a message to the Kafka topic `UPLOAD_CONSUMER_QUEUE`
    with the image ID and S3 path.

    Args:
        file (UploadFile): The image file to upload.

    Returns:
        JSONResponse: A JSON response with the image ID.
    """
    image_id = str(uuid.uuid4())
    metadata = {
        "Content-Type": "image/jpeg",
        "description": "This is a sample image uploaded with metadata",
    }
    s3_path = os.path.join(S3_FILE_ROOT_PATH, image_id)
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
    )
    logger.info(f"Image uploaded to S3: {s3_path}")

    # Gửi thông điệp đến Kafka (đính kèm ID ảnh)
    producer = mq_factory.create_producer(queue_name=UPLOAD_CONSUMER_QUEUE)
    producer.send(value={"s3_path": s3_path, "image_id": image_id})

    return JSONResponse(content={"image_id": image_id}, status_code=200)


@router.get("/list_images")
async def list_images(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(20, ge=1, le=100, description="Max records to return"),
):
    """
    List all uploaded images from MongoDB with pagination.

    Returns:
    - total: Total number of images
    - images: List of image metadata
    """
    collection = db[IMG_API_DB_UPLOAD_COLLECTION_NAME]
    total = await collection.count_documents({})
    cursor = collection.find({}, {"_id": 0}).sort("_id", -1).skip(skip).limit(limit)
    images = await cursor.to_list(length=limit)
    return JSONResponse(content={"total": total, "images": images}, status_code=200)
