import asyncio
from datetime import datetime
from io import BytesIO
import json
from openai import OpenAI
import time
from uuid import uuid4
from fastapi import File, UploadFile
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from file_upload.api_models import ALLOWED_FILE_TYPES
from misc import redis_client

# from misc import db
from misc import s3_client
from misc import mq_factory
from const import (
    FILE_UPLOAD_CONSUMER_QUEUE,
    FS_BUCKET,
    S3_FILE_ROOT_PATH,
    HLG_VECTOR_DB_ID,
)
from logs import logger
router = APIRouter(prefix="/file_upload", tags=["AUTO_QUOTATION_CONTEXT"])
# Constants
producer = mq_factory.create_producer(queue_name=FILE_UPLOAD_CONSUMER_QUEUE)


@router.post("/gen/")
async def upload_file(file: UploadFile = File(...)):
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
    if file.content_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=400, detail="Only PDF and Excel files are allowed."
        )
    file_id = str(uuid4())
    metadata = {
        "vector_db_id": HLG_VECTOR_DB_ID,
        "description": "This is a file uploaded for context of creating quotation",
    }
    
    s3_path = S3_FILE_ROOT_PATH + f"/{file_id}"
    s3_client.upload_fileobj(
        file.file, FS_BUCKET, s3_path, ExtraArgs={"Metadata": metadata}
    )
    file_type = file.content_type
    # Generate a unique request ID from image ID and time
    logger.info(f"upload file_id: {file_id} to s3\n metadata: {metadata}\n name: {file.filename} \n s3_path: {s3_path}")
    producer.send(
        value={
            "s3_path": s3_path,
            "file_id": file_id,
            "file_type": file_type,  # Add the file type to the message
        }
    )

    # Send message to Kafka
    return JSONResponse(content="File was sent for processing", status_code=200)
