import asyncio
import json
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from uuid import uuid4

from .api_models import SectionKIEInput
from misc import db, mq_factory, redis_client
from logs import logger
from const import (
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    SECTION_KIE_CONSUMER_QUEUE,
    FASTAPI_SECTION_KIE_WEBHOOK_URL,
)

router = APIRouter(prefix="/section_kie", tags=["SECTION_KIE"])
producer = mq_factory.create_producer(queue_name=SECTION_KIE_CONSUMER_QUEUE)


@router.post("/extract_key_value/")
async def section_kie_extract(body: SectionKIEInput):
    """
    Trigger Section-based KIE pipeline (LayoutXLM / LiLT / Ensemble).
    Hỗ trợ cả ảnh đơn và PDF multi-page.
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
        "webhook": FASTAPI_SECTION_KIE_WEBHOOK_URL,
        "backend": body.backend,
    }
    producer.send(value=payload)
    logger.info("SectionKIE payload sent: %s", payload)

    for _ in range(120):
        await asyncio.sleep(1)
        raw = redis_client.get(request_id)
        if raw:
            result = json.loads(raw).get("result")
            logger.info("SectionKIE result ready for image_id=%s", body.image_id)
            return JSONResponse(content={
                "status": "completed",
                "request_id": request_id,
                "result": result,
            }, status_code=200)

    return JSONResponse(content={
        "status": "timeout",
        "message": "Processing took too long, use GET /section_kie/result/{image_id}",
        "request_id": request_id,
    }, status_code=202)


@router.get("/result/{image_id}")
async def get_section_kie_result(image_id: str):
    """Lấy kết quả Section KIE theo image_id."""
    doc = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one({"image_id": image_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Image ID not found")

    ocr_result = doc.get("ocr_result")
    if not ocr_result:
        return JSONResponse(content={
            "status": "processing",
            "message": "Result not ready yet",
        }, status_code=202)

    return JSONResponse(content={
        "status": "completed",
        "result": ocr_result,
    }, status_code=200)
