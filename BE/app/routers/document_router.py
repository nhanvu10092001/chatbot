"""FastAPI router endpoints for unified file & image storage (UUIDv7 file_id, Zero-Trust user isolation)."""

import io
import logging
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.dependencies import get_db
from app.models import StorageFile
from app.schemas.document import (
    DocumentDeleteResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.services.document_service import (
    ALL_ALLOWED_EXTENSIONS,
    IMAGE_EXTENSIONS,
    classify_file,
    get_file_by_id,
    list_documents,
    save_document_metadata,
    update_document_status,
)
from app.services.file_storage import (
    get_file_from_minio,
    upload_chat_temp_image,
    upload_file_to_minio,
)
from app.services.mq_producer_service import get_mq_producer
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.document_router")

router = APIRouter()

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB across all supported file types


@router.get("/api/files", response_model=List[DocumentResponse])
@router.get("/api/documents", response_model=List[DocumentResponse])
async def get_documents(
    file_type: Optional[str] = Query(default=None, description="Filter by file_type (document, image, code, spreadsheet, presentation)"),
    status: Optional[str] = Query(default=None, description="Filter by status (indexed, processing, pending, failed)"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid = str(current_user["id"])
    logger.info(f"Listing storage files for user {uid} (file_type={file_type}, status={status})...")
    return list_documents(file_type=file_type, status=status, user_id=uid, db=db)


@router.post("/api/files/chat-image")
async def upload_chat_image_attachment(
    file: UploadFile = File(...),
    _current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Upload an image directly from the chat input for multimodal analysis & visual similarity search."""
    filename = file.filename or "chat_image.jpg"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Only image files are supported for chat image attachment. Allowed: {', '.join(sorted(IMAGE_EXTENSIONS))}",
        )

    file_bytes = await file.read()
    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"Image size exceeds {MAX_FILE_SIZE // (1024 * 1024)}MB limit.",
        )

    _, mime_type, _ = classify_file(filename)
    minio_key = upload_chat_temp_image(file_bytes, filename, content_type=mime_type)

    return {
        "status": "success",
        "minio_key": minio_key,
        "url": f"/api/files/temp/{minio_key}",
        "filename": filename,
        "mime_type": mime_type,
        "file_size": len(file_bytes),
    }


@router.get("/api/files/temp/{path:path}")
async def serve_temp_chat_image(
    path: str,
    _current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Stream a temporary chat image from MinIO."""
    try:
        file_bytes = get_file_from_minio(path)
        _, mime_type, _ = classify_file(path)
        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type=mime_type if mime_type.startswith("image/") else "image/jpeg",
            headers={"Cache-Control": "private, max-age=3600"},
        )
    except Exception as e:
        logger.warning(f"Temp image '{path}' not found: {e}")
        raise HTTPException(status_code=404, detail="Temporary image not found.")


@router.get("/api/files/{file_id}", response_model=DocumentResponse)
@router.get("/api/documents/{file_id}", response_model=DocumentResponse)
async def get_single_file(
    file_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get detailed metadata and extracted content for a specific file by UUIDv7."""
    uid = str(current_user["id"])
    item = get_file_by_id(file_id, user_id=uid, db=db)
    if not item:
        raise HTTPException(status_code=404, detail=f"File with ID '{file_id}' not found.")
    return item


@router.get("/api/files/{file_id}/content")
async def serve_file_content(
    file_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream the raw file content from MinIO by UUIDv7 file_id."""
    uid = str(current_user["id"])
    doc = db.query(StorageFile).filter(StorageFile.id == str(file_id)).first()
    if not doc or (doc.user_id and doc.user_id != uid and current_user.get("role") != "admin"):
        raise HTTPException(status_code=404, detail=f"File '{file_id}' not found.")
    try:
        file_bytes = get_file_from_minio(doc.minio_key)
        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type=doc.mime_type or "application/octet-stream",
            headers={
                "Cache-Control": "private, max-age=86400",
                "Content-Disposition": f'inline; filename="{doc.filename}"',
            },
        )
    except Exception as e:
        logger.error(f"Failed to stream file content for {file_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to stream file content: {e}")


@router.get("/api/files/{file_id}/thumbnail")
async def serve_file_thumbnail(
    file_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream the 300x300 thumbnail for an image file (falls back to original image if thumbnail not ready)."""
    uid = str(current_user["id"])
    doc = db.query(StorageFile).filter(StorageFile.id == str(file_id)).first()
    if not doc or (doc.user_id and doc.user_id != uid and current_user.get("role") != "admin"):
        raise HTTPException(status_code=404, detail=f"File '{file_id}' not found.")
    key_to_fetch = doc.thumbnail_key or (doc.minio_key if doc.file_type == "image" else None)
    if not key_to_fetch:
        raise HTTPException(status_code=404, detail="Thumbnail not available for this file.")
    try:
        file_bytes = get_file_from_minio(key_to_fetch)
        media_type = "image/jpeg" if doc.thumbnail_key else (doc.mime_type or "image/jpeg")
        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type=media_type,
            headers={"Cache-Control": "private, max-age=86400"},
        )
    except Exception as e:
        logger.error(f"Failed to stream thumbnail for {file_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to stream thumbnail: {e}")


@router.post("/api/files/upload", response_model=DocumentUploadResponse)
@router.post("/api/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid = str(current_user["id"])
    filename = file.filename or "uploaded_file"
    logger.info(f"Received file upload request from user {uid}: {filename}")

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALL_ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"File extension '{ext}' not allowed. Supported formats: "
                f"{', '.join(sorted(ALL_ALLOWED_EXTENSIONS))}"
            ),
        )

    file_bytes = await file.read()

    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds {MAX_FILE_SIZE / (1024 * 1024):.0f}MB limit.",
        )

    file_id = uuid7_str()
    file_type, mime_type, _ = classify_file(filename)

    # 1. Upload to MinIO with UUIDv7 key
    minio_key = upload_file_to_minio(
        file_bytes,
        filename,
        file_id=file_id,
        content_type=mime_type,
    )

    # 2. Save metadata (status = pending, id = UUIDv7, user_id = uid)
    doc_metadata = save_document_metadata(
        filename=filename,
        minio_key=minio_key,
        file_id=file_id,
        file_size=len(file_bytes),
        file_type=file_type,
        mime_type=mime_type,
        user_id=uid,
        db=db,
    )

    # 3. Dispatch unified extraction & indexing task via Kafka
    correlation_id = get_mq_producer().send_index_task(
        doc_id=doc_metadata["id"],
        minio_key=minio_key,
        filename=filename,
        file_type=file_type,
        mime_type=mime_type,
    )
    logger.info(
        f"Index task dispatched for file {doc_metadata['id']} "
        f"(type={file_type}, user={uid}, cid={correlation_id})"
    )

    return {
        "status": "success",
        "message": "File uploaded to storage. Extraction and indexing dispatched to worker queue.",
        "document": doc_metadata,
    }


@router.delete(
    "/api/files/{doc_id}",
    response_model=DocumentDeleteResponse,
    status_code=202,
)
@router.delete(
    "/api/documents/{doc_id}",
    response_model=DocumentDeleteResponse,
    status_code=202,
)
async def delete_uploaded_document(
    doc_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid = str(current_user["id"])
    logger.info(f"Received request from user {uid} to delete file: {doc_id}")

    doc = db.query(StorageFile).filter(StorageFile.id == str(doc_id)).first()
    if not doc or (doc.user_id and doc.user_id != uid and current_user.get("role") != "admin"):
        raise HTTPException(
            status_code=404,
            detail=f"File with ID {doc_id} not found.",
        )

    # Mark as "deleting" immediately
    update_document_status(str(doc_id), "deleting", db=db)

    # Dispatch async deletion via Kafka
    correlation_id = get_mq_producer().send_delete_task(
        doc_id=str(doc_id),
        filename=doc.filename,
        minio_key=doc.minio_key,
        file_type=doc.file_type or "document",
        thumbnail_key=doc.thumbnail_key,
    )
    logger.info(
        f"Delete task dispatched for file {doc_id} (cid={correlation_id})"
    )

    return {
        "status": "accepted",
        "message": f"File {doc_id} deletion dispatched to worker queue.",
    }
