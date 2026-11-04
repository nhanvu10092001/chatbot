"""Internal webhook endpoint for HMAC-signed worker task-completion callbacks."""

import json
import logging
from fastapi import APIRouter, Header, HTTPException, Request, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.dependencies import get_db
from app.models import Document
from app.schemas.task_messages import WebhookTaskComplete, TaskType, DocumentStatus
from app.utils.hmac_signing import verify_signature

logger = logging.getLogger("BE.routers.webhook")

router = APIRouter(prefix="/api/internal", tags=["internal"])


@router.post("/webhooks/task-complete")
async def handle_task_complete(
    request: Request,
    x_webhook_signature: str = Header(...),
    x_webhook_timestamp: str = Header(...),
    db: Session = Depends(get_db),
):
    """
    Receives HMAC-SHA256 signed completion callbacks from consumer workers.
    Updates document status in PostgreSQL and invalidates caches.
    """
    # 1. Read raw body for HMAC verification
    body_bytes = await request.body()

    if not settings.webhook_secret:
        raise HTTPException(
            status_code=500,
            detail="Webhook secret not configured on server.",
        )

    # 2. Verify HMAC-SHA256 signature
    if not verify_signature(
        payload_bytes=body_bytes,
        signature=x_webhook_signature,
        timestamp=x_webhook_timestamp,
        secret=settings.webhook_secret,
    ):
        logger.warning("Webhook HMAC verification failed — rejecting request.")
        raise HTTPException(status_code=401, detail="Invalid HMAC signature.")

    # 3. Parse validated payload
    try:
        payload_dict = json.loads(body_bytes)
        payload = WebhookTaskComplete(**payload_dict)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Invalid payload: {e}")

    logger.info(
        f"Webhook received (HMAC verified): task_type={payload.task_type} "
        f"doc_id={payload.doc_id} status={payload.status} "
        f"correlation_id={payload.correlation_id}"
    )

    doc = db.query(Document).filter(Document.id == payload.doc_id).first()
    if not doc:
        logger.warning(f"Webhook for unknown doc_id={payload.doc_id}, ignoring.")
        return {"status": "ignored", "reason": "document not found"}

    # 4. Update document status
    doc.status = payload.status.value

    if payload.task_type == TaskType.INDEX:
        if payload.chunk_count is not None and payload.chunk_count > 0:
            doc.entity_count = payload.chunk_count

    if (
        payload.task_type == TaskType.DELETE
        and payload.status == DocumentStatus.DELETED
    ):
        db.delete(doc)

    db.commit()

    # 5. Invalidate semantic cache on successful index/delete
    if payload.status in (DocumentStatus.INDEXED, DocumentStatus.DELETED):
        try:
            from app.services.cache_service import get_cache_service
            get_cache_service().invalidate()
        except Exception as e:
            logger.debug(f"Cache invalidation on webhook skipped: {e}")

    logger.info(
        f"Document {payload.doc_id} status updated to '{payload.status.value}' "
        f"via webhook."
    )
    return {"status": "ok", "doc_id": payload.doc_id}
