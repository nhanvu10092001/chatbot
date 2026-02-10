from io import BytesIO
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from uuid import uuid4
import uuid
from .api_models import REINVOCRInput, DLOCRInput
from misc import db, mq_factory, s3_client
from logs import logger
router = APIRouter(prefix="/ocr", tags=["OCR"])
from const import (
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    FS_BUCKET,
    RE_INV_OCR_CONSUMER_QUEUE,
    DL_OCR_CONSUMER_QUEUE,
)


@router.post("/receipt_invoice_ocr/")
async def send_image_for_receipt_invoice_processing(re_inv_ocr_inp: REINVOCRInput):
    """
    This function sends the image for receipt/invoice processing based on the provided image ID or URL.
    It only accepts either image_url or image_id, but not both.
    If an image URL is provided, a new image ID is generated, and the URL is sent for processing.
    If an image ID is provided, it fetches the image metadata from MongoDB.
    If the image ID is not found in the database, it raises an HTTPException with status code 404.
    The function sends a message to Kafka with the image ID (newly generated or fetched), and language.
    Once the message is sent, it returns a JSONResponse with the message "Image was sent for processing" and status code 200.
    """

    # Ensure that only one of image_url or image_id is provided
    if not (re_inv_ocr_inp.image_url or re_inv_ocr_inp.image_id):
        raise HTTPException(
            status_code=400, detail="Either image_url or image_id must be provided."
        )

    if re_inv_ocr_inp.image_url and re_inv_ocr_inp.image_id:
        raise HTTPException(
            status_code=400, detail="Provide either image_url or image_id, not both."
        )
    
    if re_inv_ocr_inp.image_url:
        logger.info("Image URL: %s", re_inv_ocr_inp.image_url)
        # Generate a new image ID for the provided URL
        image_id = str(uuid.uuid4())
        image_url = re_inv_ocr_inp.image_url
        # Prepare the message for Kafka
        message_value = {
            "image_url": image_url,  # Send the URL directly
            "image_id": image_id,
            "language": re_inv_ocr_inp.language,  # Pass the provided or default language
        }
    else:
        logger.info("Image ID: %s", re_inv_ocr_inp.image_id)
        # Fetch the image metadata from MongoDB based on the provided image ID
        image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
            {"image_id": re_inv_ocr_inp.image_id}
        )

        if not image_metadata:
            raise HTTPException(status_code=404, detail="Image ID not found")

        # Use the image ID from the request
        image_id = re_inv_ocr_inp.image_id
        s3_path = image_metadata["s3_path"]  # Get the S3 path

        # Prepare the message for Kafka
        message_value = {
            "s3_path": s3_path,  # Send the S3 path
            "image_id": image_id,
            "language": re_inv_ocr_inp.language,  # Pass the provided or default language
        }

    # Send message to Kafka
    producer = mq_factory.create_producer(queue_name=RE_INV_OCR_CONSUMER_QUEUE)
    producer.send(value=message_value)
    logger.info("Message sent to Kafka: %s", message_value)
    return JSONResponse(
        content={
            "message": "Image was sent for processing",
            "image_id": image_id,  # Include the image ID in the response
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
    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": image_id}
    )

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Ensure the image has been processed
    ocr_result = image_metadata.get("ocr_result") or {}
    if not ocr_result:
        raise HTTPException(status_code=400, detail="Image has not been processed yet")
    if ocr_result.get("re_inv_ocr_status", "") != "processed":
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    # Get the S3 path of the processed image
    processed_s3_path = ocr_result.get("re_inv_ocr_path")

    if not processed_s3_path:
        raise HTTPException(status_code=404, detail="Processed image path not found")

    # Download the processed image from MinIO
    json_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, processed_s3_path, json_stream)
    logger.info("OCR result downloaded from MinIO: %s", processed_s3_path)
    json_stream.seek(0)
    processed_data = json_stream.read().decode("utf-8")
    # Stream the processed image back to the user
    return JSONResponse(content=processed_data)


@router.post("/dl_ocr/")
async def send_image_for_dl_processing(dl_ocr_inp: DLOCRInput):
    """
    This function sends an image for processing, either using an image_url or image_id.
    If image_url is provided, it generates a new image_id and sends both through the message queue.
    If image_id is provided, it retrieves metadata from MongoDB and sends it for processing.
    """

    # Check if image_id is provided
    if dl_ocr_inp.image_id:
        logger.info("Image ID: %s", dl_ocr_inp.image_id)
        # Fetch the image metadata from MongoDB
        image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
            {"image_id": dl_ocr_inp.image_id}
        )

        if not image_metadata:
            raise HTTPException(status_code=404, detail="Image ID not found")

        # Get the S3 path from metadata
        s3_path = image_metadata["s3_path"]

        # Send message to Kafka with image_id and s3_path
        producer = mq_factory.create_producer(queue_name=DL_OCR_CONSUMER_QUEUE)
        producer.send(value={"image_id": dl_ocr_inp.image_id, "s3_path": s3_path})

        return JSONResponse(
            content={
                "message": "Image was sent for processing",
                "image_id": dl_ocr_inp.image_id,
            },
            status_code=200,
        )

    # If image_url is provided, generate a new image_id
    elif dl_ocr_inp.image_url:
        logger.info("Image URL: %s", dl_ocr_inp.image_url)
        # Generate a new image_id
        new_image_id = str(uuid4())

        # Send message to Kafka with image_url and new image_id
        producer = mq_factory.create_producer(queue_name=DL_OCR_CONSUMER_QUEUE)
        producer.send(
            value={"image_url": dl_ocr_inp.image_url, "image_id": new_image_id}
        )

        return JSONResponse(
            content={
                "message": "Image was sent for processing",
                "image_id": new_image_id,
                "image_url": dl_ocr_inp.image_url,
            },
            status_code=200,
        )

    else:
        raise HTTPException(
            status_code=400, detail="Either image_url or image_id must be provided"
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
    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": image_id}
    )

    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    # Ensure the image has been processed
    ocr_result = image_metadata.get("ocr_result") or {}
    if not ocr_result:
        raise HTTPException(status_code=400, detail="Image has not been processed yet")
    if ocr_result.get("dl_ocr_status", "") != "processed":
        raise HTTPException(status_code=400, detail="Image has not been processed yet")

    # Get the S3 path of the processed image
    processed_s3_path = ocr_result.get("dl_ocr_path")

    if not processed_s3_path:
        raise HTTPException(status_code=404, detail="Processed image path not found")

    # Download the processed image from MinIO
    json_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, processed_s3_path, json_stream)
    logger.info("OCR result downloaded from MinIO: %s", processed_s3_path)
    json_stream.seek(0)
    processed_data = json_stream.read().decode("utf-8")
    # Stream the processed image back to the user
    return JSONResponse(content=processed_data)
