"""FastAPI router endpoints for unified file & image storage (UUIDv7 file_id, Zero-Trust user isolation)."""

import io
import logging
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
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
    delete_file_from_minio,
    extract_file_text_preview_sync,
    extract_image_metadata_and_thumbnail,
    get_file_from_minio,
    upload_chat_temp_image,
    upload_file_to_minio,
)
from app.const import MAX_FILE_SIZE
from app.services.mq_producer_service import get_mq_producer
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.document_router")

router = APIRouter()


def _index_file_chunks_fallback(
    file_id: str,
    filename: str,
    file_type: str,
    ext: str,
    extracted_text: str,
    extracted_metadata: Dict[str, Any],
) -> None:
    """Best-effort in-process PGVector chunk indexing when Kafka worker is unavailable."""
    try:
        if not extracted_text or not extracted_text.strip():
            return
        from langchain_core.documents import Document as LCDocument
        from app.services.rag_service import get_indexing_service

        indexing_svc = get_indexing_service()
        text = extracted_text.strip()
        chunk_size = 1200
        overlap = 150
        chunks: List[LCDocument] = []
        step = max(1, chunk_size - overlap)
        for idx, start in enumerate(range(0, len(text), step)):
            piece = text[start : start + chunk_size]
            if not piece.strip():
                continue
            chunks.append(
                LCDocument(
                    page_content=piece,
                    metadata={
                        "file_id": file_id,
                        "source": filename,
                        "filename": filename,
                        "file_type": file_type,
                        "extension": ext,
                        "chunk_index": idx,
                    },
                )
            )
        if chunks and hasattr(indexing_svc, "vector_store") and indexing_svc.vector_store:
            indexing_svc.vector_store.add_documents(chunks)
            update_document_status(
                file_id,
                "indexed",
                chunk_count=len(chunks),
                extras=extracted_metadata,
            )
    except Exception as e:
        logger.debug(f"In-process vector indexing fallback skipped for {file_id}: {e}")


def _process_and_store_uploaded_file(
    file_bytes: bytes,
    filename: str,
    uid: str,
    db: Session,
    background_tasks: Optional[BackgroundTasks] = None,
) -> Dict[str, Any]:
    """Unified upload pipeline: MinIO upload, sync thumbnail/text preview extraction, DB save, and Kafka/BG dispatch."""
    file_id = uuid7_str()
    file_type, mime_type, ext = classify_file(filename)

    # 1. Upload raw file to MinIO with UUIDv7 key.
    # upload_file_to_minio raises on failure — we propagate it so the endpoint returns
    # a 503 and no Kafka indexing task is ever dispatched for a file that wasn't stored.
    try:
        minio_key = upload_file_to_minio(
            file_bytes,
            filename,
            file_id=file_id,
            content_type=mime_type,
        )
    except Exception as upload_err:
        logger.error(f"MinIO upload failed for '{filename}' (user={uid}): {upload_err}")
        raise HTTPException(
            status_code=503,
            detail="File storage is temporarily unavailable. Please try again later.",
        ) from upload_err

    # 2. Synchronously extract image thumbnail/dimensions OR document/code/spreadsheet text preview
    width: Optional[int] = None
    height: Optional[int] = None
    thumbnail_key: Optional[str] = None
    extracted_meta: Dict[str, Any] = {}
    initial_status = "indexed"
    initial_chunks = 1

    if file_type == "image":
        img_meta, thumbnail_key = extract_image_metadata_and_thumbnail(file_bytes, file_id=file_id)
        width = img_meta.get("width")
        height = img_meta.get("height")
        if not thumbnail_key:
            thumbnail_key = img_meta.get("thumbnail_key")
        extracted_meta = {
            k: v
            for k, v in img_meta.items()
            if k not in ("width", "height", "thumbnail_key") and v is not None
        }
    else:
        text_meta = extract_file_text_preview_sync(
            file_bytes=file_bytes,
            filename=filename,
            file_type=file_type,
            ext=ext,
        )
        extracted_meta = text_meta
        extracted_text = text_meta.get("extracted_text") or ""
        if extracted_text:
            initial_chunks = max(1, (len(extracted_text) // 1000) + 1)
        elif text_meta.get("is_scanned"):
            initial_status = "processing"
            initial_chunks = 0

    # 3. Save metadata to PostgreSQL (with fallback to memory store)
    doc_metadata = save_document_metadata(
        filename=filename,
        minio_key=minio_key,
        file_id=file_id,
        file_size=len(file_bytes),
        file_type=file_type,
        mime_type=mime_type,
        user_id=uid,
        width=width,
        height=height,
        thumbnail_key=thumbnail_key,
        extracted_metadata=extracted_meta,
        status=initial_status,
        chunk_count=initial_chunks,
        db=db,
    )

    # 4. Dispatch async extraction & indexing task via Kafka (non-blocking if Kafka is down)
    try:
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
    except Exception as mq_err:
        logger.warning(f"Kafka producer unavailable for {file_id}, using background fallback: {mq_err}")

    if background_tasks is not None and file_type != "image":
        extracted_text = extracted_meta.get("extracted_text") or ""
        if extracted_text:
            background_tasks.add_task(
                _index_file_chunks_fallback,
                file_id,
                filename,
                file_type,
                ext,
                extracted_text,
                extracted_meta,
            )

    return doc_metadata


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
@router.post("/api/files/chat-attachment")
async def upload_chat_image_attachment(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload any supported file or image directly from the chat input for multimodal & RAG analysis."""
    uid = str(current_user["id"])
    filename = file.filename or "chat_attachment"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALL_ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"File extension '{ext}' is not supported. Allowed formats: "
                f"{', '.join(sorted(ALL_ALLOWED_EXTENSIONS))}"
            ),
        )

    file_bytes = await file.read()
    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds {MAX_FILE_SIZE // (1024 * 1024)}MB limit.",
        )

    doc_metadata = _process_and_store_uploaded_file(
        file_bytes=file_bytes,
        filename=filename,
        uid=uid,
        db=db,
        background_tasks=background_tasks,
    )
    file_id = doc_metadata["id"]
    minio_key = doc_metadata["minio_key"]
    file_type = doc_metadata["file_type"]
    thumbnail_url = doc_metadata.get("thumbnail_url")
    content_url = doc_metadata.get("content_url") or f"/api/files/{file_id}/content"
    preview_url = (thumbnail_url or f"/api/files/temp/{minio_key}") if file_type == "image" else content_url

    return {
        "status": "success",
        "file_id": file_id,
        "minio_key": minio_key,
        "temp_key": minio_key,
        "url": preview_url,
        "preview_url": preview_url,
        "thumbnail_url": thumbnail_url,
        "content_url": content_url,
        "filename": filename,
        "file_type": file_type,
        "mime_type": doc_metadata["mime_type"],
        "extension": doc_metadata["extension"],
        "file_size": len(file_bytes),
        "width": doc_metadata.get("width"),
        "height": doc_metadata.get("height"),
        "document": doc_metadata,
    }


@router.get("/api/files/temp/{path:path}")
async def serve_temp_chat_image(
    path: str,
    _current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Stream a chat attachment or temporary image from MinIO."""
    try:
        file_bytes = get_file_from_minio(path)
        _, mime_type, _ = classify_file(path)
        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type=mime_type or "application/octet-stream",
            headers={"Cache-Control": "private, max-age=3600"},
        )
    except Exception as e:
        logger.warning(f"Temp attachment '{path}' not found: {e}")
        raise HTTPException(status_code=404, detail="Temporary file not found.")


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
    if not doc or (doc.user_id != uid and current_user.get("role") != "admin"):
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
    """Stream the 300x300 thumbnail for an image file (generates on-the-fly if thumbnail not yet stored)."""
    uid = str(current_user["id"])
    doc = db.query(StorageFile).filter(StorageFile.id == str(file_id)).first()
    if not doc or (doc.user_id != uid and current_user.get("role") != "admin"):
        raise HTTPException(status_code=404, detail=f"File '{file_id}' not found.")
    if doc.file_type != "image" and not doc.thumbnail_key:
        raise HTTPException(status_code=404, detail="Thumbnail not available for this file.")
    try:
        if doc.thumbnail_key:
            try:
                thumb_bytes = get_file_from_minio(doc.thumbnail_key)
                return StreamingResponse(
                    io.BytesIO(thumb_bytes),
                    media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=86400"},
                )
            except Exception:
                pass
        # Fallback: load original image and generate thumbnail on-the-fly
        file_bytes = get_file_from_minio(doc.minio_key)
        img_meta = extract_image_metadata_and_thumbnail(file_bytes, file_id=str(doc.id))
        if img_meta.get("thumbnail_key"):
            update_document_status(
                str(doc.id),
                doc.status or "indexed",
                extras=img_meta,
                db=db,
            )
            try:
                thumb_bytes = get_file_from_minio(img_meta["thumbnail_key"])
                return StreamingResponse(
                    io.BytesIO(thumb_bytes),
                    media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=86400"},
                )
            except Exception:
                pass
        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type=doc.mime_type or "image/jpeg",
            headers={"Cache-Control": "private, max-age=86400"},
        )
    except Exception as e:
        logger.error(f"Failed to stream thumbnail for {file_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to stream thumbnail: {e}")


@router.post("/api/files/upload", response_model=DocumentUploadResponse)
@router.post("/api/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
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

    doc_metadata = _process_and_store_uploaded_file(
        file_bytes=file_bytes,
        filename=filename,
        uid=uid,
        db=db,
        background_tasks=background_tasks,
    )

    return {
        "status": "success",
        "message": "File uploaded to storage. Extraction and indexing dispatched.",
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
    if not doc or (doc.user_id != uid and current_user.get("role") != "admin"):
        raise HTTPException(
            status_code=404,
            detail=f"File with ID {doc_id} not found.",
        )

    minio_key = doc.minio_key
    thumbnail_key = doc.thumbnail_key
    filename = doc.filename
    file_type = doc.file_type or "document"

    # Mark as "deleting" immediately
    update_document_status(str(doc_id), "deleting", db=db)

    # Dispatch async deletion via Kafka, with immediate in-process fallback if Kafka is offline
    dispatched = False
    try:
        correlation_id = get_mq_producer().send_delete_task(
            doc_id=str(doc_id),
            filename=filename,
            minio_key=minio_key,
            file_type=file_type,
            thumbnail_key=thumbnail_key,
        )
        dispatched = bool(correlation_id)
        logger.info(f"Delete task dispatched for file {doc_id} (cid={correlation_id})")
    except Exception as mq_err:
        logger.warning(f"Kafka delete dispatch failed for {doc_id}: {mq_err}")

    if not dispatched:
        try:
            delete_file_from_minio(minio_key)
            if thumbnail_key:
                delete_file_from_minio(thumbnail_key)
            db.delete(doc)
            db.commit()
        except Exception as del_err:
            logger.warning(f"Fallback delete cleanup error for {doc_id}: {del_err}")

    return {
        "status": "accepted",
        "message": f"File {doc_id} deletion dispatched to worker queue.",
    }
