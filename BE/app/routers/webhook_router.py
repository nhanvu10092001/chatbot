"""Internal webhook endpoint for HMAC-signed worker task-completion callbacks (UUIDv7 file_id)."""

import json
import logging
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.dependencies import get_db
from app.models import StorageFile
from app.schemas.task_messages import DocumentStatus, TaskType, WebhookTaskComplete
from app.services.document_service import update_document_status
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
    Updates file status and rich extracted metadata in PostgreSQL and invalidates caches.
    """
    body_bytes = await request.body()

    if not settings.webhook_secret:
        raise HTTPException(
            status_code=500,
            detail="Webhook secret not configured on server.",
        )

    if not verify_signature(
        payload_bytes=body_bytes,
        signature=x_webhook_signature,
        timestamp=x_webhook_timestamp,
        secret=settings.webhook_secret,
    ):
        logger.warning("Webhook HMAC verification failed — rejecting request.")
        raise HTTPException(status_code=401, detail="Invalid HMAC signature.")

    try:
        payload_dict = json.loads(body_bytes)
        payload = WebhookTaskComplete(**payload_dict)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Invalid payload: {e}")

    file_id = str(payload.doc_id)
    logger.info(
        f"Webhook received (HMAC verified): task_type={payload.task_type} "
        f"file_id={file_id} status={payload.status} "
        f"correlation_id={payload.correlation_id}"
    )

    doc = db.query(StorageFile).filter(StorageFile.id == file_id).first()
    if not doc:
        logger.warning(f"Webhook for unknown file_id={file_id}, ignoring.")
        return {"status": "ignored", "reason": "file not found"}

    if (
        payload.task_type == TaskType.DELETE
        and payload.status == DocumentStatus.DELETED
    ):
        db.delete(doc)
        db.commit()
    else:
        extras = dict(payload.extras or {})
        if payload.error:
            extras["last_error"] = payload.error
        update_document_status(
            doc_id=file_id,
            status=payload.status.value,
            chunk_count=payload.chunk_count or 0,
            extras=extras,
            db=db,
        )

    # Invalidate semantic cache on successful index/delete
    if payload.status in (DocumentStatus.INDEXED, DocumentStatus.DELETED):
        try:
            from app.services.cache_service import get_cache_service
            get_cache_service().invalidate()
        except Exception as e:
            logger.debug(f"Cache invalidation on webhook skipped: {e}")

    logger.info(
        f"File {file_id} status updated to '{payload.status.value}' via webhook."
    )
    return {"status": "ok", "doc_id": file_id}
