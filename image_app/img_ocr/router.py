from io import BytesIO
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient
from mq.mq_factory_creator import create_factory
from botocore.client import Config
import boto3
from .api_models import REINVOCRInput, DLOCRInput

router = APIRouter()
from const import (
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

@router.post("/receipt_invoice_ocr/")
async def send_image_for_receipt_invoice_processing(re_inv_ocr_inp: REINVOCRInput):
    """
    This function sends the image ID to a message queue for processing.
    It fetches the image metadata from MongoDB based on the provided image ID.
    If the image ID is not found in the database, it raises an HTTPException with status code 404.
    The function then sends a message to Kafka with the image ID, the original S3 path, and language.
    Once the message is sent, it returns a JSONResponse with the message "Image was sent for processing" and status code 200.
    """
    # Fetch the image metadata from MongoDB
    image_metadata = await db["image_upload"].find_one(
        {"image_id": re_inv_ocr_inp.image_id}
    )

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Get the S3 path from metadata
    s3_path = image_metadata["s3_path"]

    # Send message to Kafka with image_id, s3_path, and language
    producer = factory.create_producer(queue_name="img_re_inv_ocr")
    producer.send(
        value={
            "s3_path": s3_path,
            "image_id": re_inv_ocr_inp.image_id,
            "language": re_inv_ocr_inp.language,  # Pass the provided or default language
        }
    )

    return JSONResponse(
        content={
            "message": "Image was sent for processing",
            "language": re_inv_ocr_inp.language,
        },
        status_code=200,
    )


@router.get("/get_re_inv_ocr/{image_id}")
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
        image_metadata.get("ocr_result", None)
        and image_metadata["ocr_result"].get("re_inv_ocr_status", "") != "processed"
    ):
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    # Get the S3 path of the processed image
    processed_s3_path = image_metadata["ocr_result"].get("re_inv_ocr_path")

    if not processed_s3_path:
        raise HTTPException(status_code=404, detail="Processed image path not found")

    # Download the processed image from MinIO
    json_stream = BytesIO()
    s3_client = boto3.client(
        "s3",
        endpoint_url=f"http://{FS_ENDPOINT}",  # Change to https if using SSL
        aws_access_key_id=FS_ACCESS_KEY,
        aws_secret_access_key=FS_SECRET_KEY,
        config=Config(signature_version="s3v4"),
        # region_name=os.getenv("MINIO_REGION", "us-east-1")  # Set a default region
    )
    s3_client.download_fileobj(FS_BUCKET, processed_s3_path, json_stream)
    json_stream.seek(0)
    processed_data = json_stream.read().decode("utf-8")
    # Stream the processed image back to the user
    return JSONResponse(content=processed_data)


@router.post("/dl_ocr/")
async def send_image_for_dl_processing(dl_ocr_inp: DLOCRInput):
    """
    This function sends the image ID to a message queue for processing.
    It fetches the image metadata from MongoDB based on the provided image ID.
    If the image ID is not found in the database, it raises an HTTPException with status code 404.
    The function then sends a message to Kafka with the image ID, the original S3 path, and language.
    Once the message is sent, it returns a JSONResponse with the message "Image was sent for processing" and status code 200.
    """
    # Fetch the image metadata from MongoDB
    image_metadata = await db["image_upload"].find_one(
        {"image_id": dl_ocr_inp.image_id}
    )

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Get the S3 path from metadata
    s3_path = image_metadata["s3_path"]

    # Send message to Kafka with image_id, s3_path, and language
    producer = factory.create_producer(queue_name="img_dl_ocr")
    producer.send(
        value={
            "s3_path": s3_path,
            "image_id": dl_ocr_inp.image_id,
        }
    )

    return JSONResponse(
        content={
            "message": "Image was sent for processing"
        },
        status_code=200,
    )


@router.get("/get_dl_ocr/{image_id}")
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
        image_metadata.get("ocr_result", None)
        and image_metadata["ocr_result"].get("dl_ocr_status", "") != "processed"
    ):
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    # Get the S3 path of the processed image
    processed_s3_path = image_metadata["ocr_result"].get("dl_ocr_path")

    if not processed_s3_path:
        raise HTTPException(status_code=404, detail="Processed image path not found")

    # Download the processed image from MinIO
    json_stream = BytesIO()
    s3_client = boto3.client(
        "s3",
        endpoint_url=f"http://{FS_ENDPOINT}",  # Change to https if using SSL
        aws_access_key_id=FS_ACCESS_KEY,
        aws_secret_access_key=FS_SECRET_KEY,
        config=Config(signature_version="s3v4"),
        # region_name=os.getenv("MINIO_REGION", "us-east-1")  # Set a default region
    )
    s3_client.download_fileobj(FS_BUCKET, processed_s3_path, json_stream)
    json_stream.seek(0)
    processed_data = json_stream.read().decode("utf-8")
    # Stream the processed image back to the user
    return JSONResponse(content=processed_data)
