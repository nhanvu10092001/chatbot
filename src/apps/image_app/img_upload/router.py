"""
PRODUCER
"""

from fastapi import APIRouter, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse
import uuid
from misc import s3_client, mq_factory, db
from const import FS_BUCKET, S3_FILE_ROOT_PATH, UPLOAD_CONSUMER_QUEUE, IMG_API_DB_UPLOAD_COLLECTION_NAME
from logs import logger

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/tiff"}
ALLOWED_PDF_TYPES = {"application/pdf"}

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
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{file.content_type}'. Allowed: {sorted(ALLOWED_IMAGE_TYPES)}"
        )
    image_id = str(uuid.uuid4()) # Tạo ID cho ảnh
    metadata = {
        "Content-Type": "image/jpeg",  # Specify content type
        "description": "This is a sample image uploaded with metadata",
    }
    s3_path = S3_FILE_ROOT_PATH + f"/{image_id}"
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
    )
    logger.info(f"Image uploaded to S3: {s3_path}")
    
    # Gửi thông điệp đến Kafka (đính kèm ID ảnh)
    producer = mq_factory.create_producer(queue_name=UPLOAD_CONSUMER_QUEUE) # Gửi message vào hàng đợi
    producer.send(value={"s3_path": s3_path, "image_id": image_id})

    return JSONResponse(content={"image_id": image_id}, status_code=200)


@router.post("/upload_pdf")
async def upload_pdf(file: UploadFile = File(...)):
    if file.content_type not in ALLOWED_PDF_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{file.content_type}'. Allowed: {sorted(ALLOWED_PDF_TYPES)}"
        )
    image_id = str(uuid.uuid4())
    s3_path = S3_FILE_ROOT_PATH + f"/{image_id}.pdf"
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path,
        ExtraArgs={"Metadata": {"Content-Type": "application/pdf"}}
    )
    logger.info(f"PDF uploaded to S3: {s3_path}")

    producer = mq_factory.create_producer(queue_name=UPLOAD_CONSUMER_QUEUE)
    producer.send(value={"s3_path": s3_path, "image_id": image_id})

    return JSONResponse(content={"image_id": image_id}, status_code=200)
