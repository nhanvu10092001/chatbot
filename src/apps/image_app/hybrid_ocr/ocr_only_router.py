import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from .api_models import HybridOCRInput
from misc import db, mq_factory
from logs import logger
from const import (
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    OCR_CONSUMER_QUEUE,
    FASTAPI_OCR_WEBHOOK_URL,
)

router = APIRouter(prefix="/ocr_only", tags=["OCR_ONLY"])
producer = mq_factory.create_producer(queue_name=OCR_CONSUMER_QUEUE)


@router.post("/extract/")
async def ocr_only_extract(body: HybridOCRInput):
    """
    Trigger OCR-only pipeline (no KIE). Returns raw text words with bounding boxes.
    """
    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": body.image_id}
    )
    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    s3_path = image_metadata["s3_path"]
    request_id = f"{str(uuid4())}-{time.time()}"

    payload = {
        "s3_path": s3_path,
        "image_id": body.image_id,
        "request_id": request_id,
        "webhook": FASTAPI_OCR_WEBHOOK_URL,
    }
    producer.send(value=payload)
    logger.info("OCR-only payload sent: %s", payload)

    return JSONResponse(content={
        "status":     "processing",
        "message":    "Job queued. Poll GET /ocr_only/result/{image_id} for the result.",
        "request_id": request_id,
        "image_id":   body.image_id,
    }, status_code=202)


@router.get("/result/{image_id}")
async def get_ocr_only_result(image_id: str):
    """Get OCR-only result by image_id."""
    doc = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one({"image_id": image_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Image ID not found")

    ocr_result = doc.get("ocr_only_result")
    if not ocr_result:
        return JSONResponse(content={
            "status": "processing",
            "message": "Result not ready yet",
        }, status_code=202)

    return JSONResponse(content={
        "status": "completed",
        "result": ocr_result,
    }, status_code=200)
