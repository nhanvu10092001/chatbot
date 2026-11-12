"""Internal webhook endpoint for HMAC-signed worker task-completion callbacks (UUIDv7 file_id).

Endpoints:
  POST /api/internal/webhooks/task-complete
      Receives HMAC-SHA256 signed callbacks from Kafka consumers (index / delete workers).
      Verifies the signature, updates the ``files`` table in PostgreSQL, invalidates the
      semantic cache, and broadcasts a live SSE event to connected browser clients.

  GET  /api/internal/events/files
      Server-Sent Events stream consumed by the frontend to receive real-time file-status
      updates (indexed, failed, deleted, processing) without polling.
"""

import asyncio
import json
import logging
from typing import Any, AsyncIterator

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.dependencies import get_db
from app.models import StorageFile
from app.schemas.task_messages import DocumentStatus, TaskType, WebhookTaskComplete
from app.services.document_service import update_document_status
from app.services.file_event_bus import broadcast_file_event, subscribe, unsubscribe
from app.utils.hmac_signing import verify_signature
from app.auth.dependencies import get_current_user

logger = logging.getLogger("BE.routers.webhook")

router = APIRouter(prefix="/api/internal", tags=["internal"])

_SSE_HEARTBEAT_INTERVAL = 15  # seconds between keep-alive comments


# ---------------------------------------------------------------------------
# Worker → Backend webhook
# ---------------------------------------------------------------------------

@router.post("/webhooks/task-complete")
async def handle_task_complete(
    request: Request,
    x_webhook_signature: str = Header(...),
    x_webhook_timestamp: str = Header(...),
    db: Session = Depends(get_db),
):
    """
    Receives HMAC-SHA256 signed completion callbacks from consumer workers.

    - Verifies timestamp (5-minute replay window) + HMAC-SHA256 signature.
    - Updates ``files`` table: status, chunk_count, extracted metadata, dimensions, etc.
    - For ``task_type=delete`` + ``status=deleted``: hard-deletes the DB row.
    - Invalidates the semantic cache on successful index / delete.
    - Broadcasts a live SSE event to all connected browser clients via the file event bus.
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

    # --- Apply DB update ---------------------------------------------------
    if (
        payload.task_type == TaskType.DELETE
        and payload.status == DocumentStatus.DELETED
    ):
        db.delete(doc)
        db.commit()
        logger.info(f"File {file_id} hard-deleted from DB via webhook.")
    else:
        # Prevent index worker callbacks from overriding deleting/deleted state
        if payload.task_type == TaskType.INDEX and doc.status in (
            DocumentStatus.DELETING.value,
            DocumentStatus.DELETED.value,
        ):
            logger.info(
                f"Ignoring {payload.task_type.value} webhook (status={payload.status.value}) "
                f"for file {file_id} because current DB status is '{doc.status}'."
            )
            return {"status": "ignored", "reason": f"file is {doc.status}"}

        extras: dict[str, Any] = dict(payload.extras or {})
        if payload.error:
            extras["last_error"] = payload.error
        update_document_status(
            doc_id=file_id,
            status=payload.status.value,
            chunk_count=payload.chunk_count or 0,
            extras=extras,
            db=db,
        )
        logger.info(
            f"File {file_id} status → '{payload.status.value}' "
            f"(chunks={payload.chunk_count}) via webhook."
        )

    # --- Invalidate semantic cache ----------------------------------------
    if payload.status in (DocumentStatus.INDEXED, DocumentStatus.DELETED):
        try:
            from app.services.cache_service import get_cache_service
            get_cache_service().invalidate()
        except Exception as e:
            logger.debug(f"Cache invalidation on webhook skipped: {e}")

    # --- Broadcast live SSE event to connected clients -------------------
    event: dict[str, Any] = {
        "file_id": file_id,
        "task_type": payload.task_type.value,
        "status": payload.status.value,
        "chunk_count": payload.chunk_count,
        "correlation_id": payload.correlation_id,
    }
    if payload.error:
        event["error"] = payload.error
    if payload.extras:
        # Surface useful display metadata (dimensions, caption, etc.)
        for key in ("width", "height", "caption", "thumbnail_key", "content_preview"):
            if payload.extras.get(key) is not None:
                event[key] = payload.extras[key]

    broadcast_file_event(event)

    return {"status": "ok", "doc_id": file_id}


# ---------------------------------------------------------------------------
# Frontend SSE stream — real-time file status events
# ---------------------------------------------------------------------------

async def _sse_event_generator(queue: asyncio.Queue) -> AsyncIterator[str]:
    """Yield SSE-formatted strings from the per-client queue until the client disconnects."""
    try:
        while True:
            try:
                # Wait up to heartbeat interval before sending a keep-alive comment.
                payload = await asyncio.wait_for(
                    queue.get(), timeout=_SSE_HEARTBEAT_INTERVAL
                )
                yield f"data: {payload}\n\n"
            except asyncio.TimeoutError:
                # Keep-alive — prevents proxy / browser from closing idle connections.
                yield ": heartbeat\n\n"
    except asyncio.CancelledError:
        pass
    finally:
        unsubscribe(queue)


@router.get("/events/files")
async def file_status_sse(
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    """
    Server-Sent Events stream for real-time file processing status updates.

    The browser connects once and receives ``data: {...}`` messages whenever the
    backend processes a worker webhook (indexed, failed, deleted, processing).

    Event shape::

        data: {
            "file_id": "<uuid7>",
            "task_type": "index" | "delete",
            "status": "processing" | "indexed" | "failed" | "deleted",
            "chunk_count": 42,
            "correlation_id": "...",
            "error": "...",        // only on failure
            "caption": "...",      // only for images
            "width": 1920,
            "height": 1080
        }

    Usage (TypeScript)::

        const es = new EventSource('/api/internal/events/files');
        es.onmessage = (e) => {
            const event = JSON.parse(e.data);
            // update React state for event.file_id
        };
    """
    queue = subscribe()

    async def _stream():
        async for chunk in _sse_event_generator(queue):
            if await request.is_disconnected():
                break
            yield chunk

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # disable nginx buffering
            "Connection": "keep-alive",
        },
    )
