import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from .api_models import PipelineExtractInput
from ._routing import PIPELINE_ROUTES
from misc import db, mq_factory
from logs import logger
from const import IMG_API_DB_UPLOAD_COLLECTION_NAME

router = APIRouter(prefix="/pipeline", tags=["Pipeline"])

# Pre-create one producer per pipeline to avoid per-request overhead
_producers = {
    pipeline_type: mq_factory.create_producer(queue_name=route["queue"])
    for pipeline_type, route in PIPELINE_ROUTES.items()
}


@router.post("/extract/")
async def pipeline_extract(body: PipelineExtractInput):
    """
    Unified extraction endpoint.  Routes to the appropriate consumer based on
    pipeline_type — queue names are internal and never exposed to the client.

    Example:
        POST /pipeline/extract/
        {
            "image_id": "abc123",
            "pipeline_type": "section_kie",
            "options": { "backend": "lilt" }
        }
    """
    route = PIPELINE_ROUTES[body.pipeline_type]  # Literal guarantees key exists

    image_metadata = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one(
        {"image_id": body.image_id}
    )
    if not image_metadata:
        raise HTTPException(status_code=404, detail="Image ID not found")

    request_id = f"{uuid4()}-{time.time()}"
    payload = {
        "s3_path":    image_metadata["s3_path"],
        "image_id":   body.image_id,
        "request_id": request_id,
        "webhook":    route["webhook"],
        **(body.options or {}),
    }

    _producers[body.pipeline_type].send(value=payload)
    logger.info(
        "Pipeline extract dispatched: pipeline_type=%s image_id=%s request_id=%s",
        body.pipeline_type, body.image_id, request_id,
    )

    return JSONResponse(content={
        "status":        "processing",
        "message":       "Job queued. Poll GET /pipeline/result/{image_id} for the result.",
        "request_id":    request_id,
        "image_id":      body.image_id,
        "pipeline_type": body.pipeline_type,
    }, status_code=202)


@router.get("/result/{image_id}")
async def get_pipeline_result(image_id: str):
    """Poll for a previously submitted extraction result."""
    doc = await db[IMG_API_DB_UPLOAD_COLLECTION_NAME].find_one({"image_id": image_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Image ID not found")

    ocr_result = doc.get("ocr_result")
    if not ocr_result:
        return JSONResponse(content={
            "status":  "processing",
            "message": "Result not ready yet",
        }, status_code=202)

    return JSONResponse(content={
        "status": "completed",
        "result": ocr_result,
    }, status_code=200)
