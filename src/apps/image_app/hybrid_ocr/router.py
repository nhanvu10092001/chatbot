import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from .api_models import HybridOCRInput
from misc import db, mq_factory
from logs import logger

from const import (
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    HYBRID_OCR_CONSUMER_QUEUE,
    FASTAPI_HYBRID_OCR_WEBHOOK_URL,
)

router = APIRouter(prefix="/hybrid_ocr", tags=["HYBRID_OCR"])
producer = mq_factory.create_producer(queue_name=HYBRID_OCR_CONSUMER_QUEUE)


@router.post("/extract_key_value/")
async def send_image_for_processing(hybrid_ocr_input: HybridOCRInput):
    """
    Send Image or PDF For Processing

    **extract_fields** (optional): a dict of fields to extract, where each key is the field name
    and the value is an object with an optional `description`.

    Example:
    ```json
    {
      "image_id": "abc123",
      "extract_fields": {
        "invoice_number": { "description": "The invoice number" },
        "total_amount":   { "description": "Total amount to pay" }
      },
      "prompt": ""
    }
    ```
    """
    # Tìm metadata trong MongoDB
    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": hybrid_ocr_input.image_id}
    )
    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")
    logger.info("Hybrid OCR Image ID: %s", hybrid_ocr_input.image_id)

    s3_path = image_metadata["s3_path"]
    request_id = f"{str(uuid4())}-{time.time()}"

    # Gửi 1 message cho consumer (bất kể PDF hay ảnh)
    payload = {
        "s3_path": s3_path,
        "image_id": hybrid_ocr_input.image_id,
        "request_id": request_id,
        "webhook": FASTAPI_HYBRID_OCR_WEBHOOK_URL,
        "extract_fields": {k: v.model_dump() for k, v in hybrid_ocr_input.extract_fields.items()} if hybrid_ocr_input.extract_fields else None,
        "prompt": hybrid_ocr_input.prompt or None,
    }
    producer.send(value=payload)
    logger.info("Payload sent to queue: %s", payload)

    return JSONResponse(content={
        "status":     "processing",
        "message":    "Job queued. Poll GET /hybrid_ocr/result/{image_id} for the result.",
        "request_id": request_id,
        "image_id":   hybrid_ocr_input.image_id,
        "extract_fields": {k: v.model_dump() for k, v in hybrid_ocr_input.extract_fields.items()} if hybrid_ocr_input.extract_fields else None,
        "prompt": hybrid_ocr_input.prompt or None,
    }, status_code=202)


@router.get("/result/{image_id}")
async def get_ocr_result(image_id: str):
    """Lấy kết quả OCR theo image_id"""
    doc = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": image_id}
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Image ID not found")

    ocr_result = doc.get("ocr_result")
    if not ocr_result:
        return JSONResponse(content={
            "status": "processing",
            "message": "OCR result not ready yet",
        }, status_code=202)

    return JSONResponse(content={
        "status": "completed",
        "result": ocr_result,
    }, status_code=200) 
