from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse
import uuid
from misc import s3_client, mq_factory
from const import FS_BUCKET, S3_FILE_ROOT_PATH, UPLOAD_CONSUMER_QUEUE
from logs import logger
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
        "Content-Type": "image/jpeg",  # Specify content type
        "description": "This is a sample image uploaded with metadata",
    }
    s3_path = S3_FILE_ROOT_PATH + f"/{image_id}"
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
    )
    logger.info(f"Image uploaded to S3: {s3_path}")
    
    # Gửi thông điệp đến Kafka (đính kèm ID ảnh)
    producer = mq_factory.create_producer(queue_name=UPLOAD_CONSUMER_QUEUE)
    producer.send(value={"s3_path": s3_path, "image_id": image_id})

    return JSONResponse(content={"image_id": image_id}, status_code=200)
