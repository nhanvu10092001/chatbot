"""FastAPI router endpoints for unified file & image storage (UUIDv7 file_id, Zero-Trust user isolation)."""

import io
import logging
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.dependencies import get_db
from app.models import StorageFile
from app.schemas.document import (
    ChunkItemResponse,
    DocumentChunkListResponse,
    DocumentDeleteResponse,
    DocumentResponse,
    DocumentUploadResponse,
    UpdateChunkRequest,
    UpdateChunkResponse,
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
    scope_type: str = "global",
    thread_id: Optional[str] = None,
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
    initial_status = "queued"
    initial_chunks = 0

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

        # Synchronously compute and store CLIP ViT-L-14 vector into PGVector 'images' collection
        # so that visual similarity and cross-modal queries work immediately without waiting for background tasks
        try:
            from app.services.clip_client import store_clip_vector_sync

            store_clip_vector_sync(
                file_id=file_id,
                filename=filename,
                minio_key=minio_key,
                thumbnail_key=thumbnail_key,
                width=width,
                height=height,
                mime_type=mime_type,
                file_bytes=file_bytes,
                db=db,
            )
            extracted_meta["clip_indexed"] = True
        except Exception as clip_sync_err:
            logger.warning(
                f"Sync CLIP vector indexing skipped for image '{filename}' ({file_id}): {clip_sync_err}"
            )
    else:
        text_meta = extract_file_text_preview_sync(
            file_bytes=file_bytes,
            filename=filename,
            file_type=file_type,
            ext=ext,
        )
        extracted_meta = text_meta

    # 3. Save metadata to PostgreSQL with status="queued" (with fallback to memory store)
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
        scope_type=scope_type,
        thread_id=thread_id,
        db=db,
    )

    # 4. Dispatch async extraction & indexing task via Kafka (worker reads user LLM directly from DB)
    kafka_dispatched = False
    try:
        correlation_id = get_mq_producer().send_index_task(
            doc_id=doc_metadata["id"],
            minio_key=minio_key,
            filename=filename,
            file_type=file_type,
            mime_type=mime_type,
            llm_config=None,
            parsing_strategy="vlm" if ext == ".pdf" else None,
        )
        kafka_dispatched = True
        logger.info(
            f"Index task dispatched for file {doc_metadata['id']} "
            f"(type={file_type}, user={uid}, cid={correlation_id})"
        )
    except Exception as mq_err:
        logger.warning(f"Kafka producer unavailable for {file_id}, using background fallback: {mq_err}")

    # Fallback to in-process background worker ONLY if Kafka queue dispatch failed
    if not kafka_dispatched and background_tasks is not None and file_type != "image":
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
    scope: Optional[str] = Query(default=None, description="Filter by scope: 'global', 'thread', or 'all'"),
    thread_id: Optional[str] = Query(default=None, description="Thread ID filter (used with scope='thread')"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid = str(current_user["id"])
    logger.info(f"Listing storage files for user {uid} (file_type={file_type}, status={status}, scope={scope})...")
    results = list_documents(file_type=file_type, status=status, user_id=uid, db=db)
    if scope == "thread":
        if not thread_id or not thread_id.strip():
            return []
        clean_tid = thread_id.strip()
        results = [r for r in results if r.get("scope_type") == "thread" and r.get("thread_id") == clean_tid]
    elif scope != "all":
        # Default to global files so thread-scoped files never leak into global storage modals or other threads
        results = [r for r in results if (r.get("scope_type") or "global") == "global"]
    return results


@router.post("/api/files/chat-image")
@router.post("/api/files/chat-attachment")
async def upload_chat_image_attachment(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    thread_id: Optional[str] = Form(None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload any supported file or image directly from the chat input for multimodal & RAG analysis."""
    uid = str(current_user["id"])
    clean_tid = thread_id.strip() if (thread_id and thread_id.strip()) else None

    if clean_tid:
        from app.services.thread_file_service import (
            ThreadFileAccessError,
            ThreadFileLimitError,
            check_thread_file_capacity,
        )
        try:
            check_thread_file_capacity(clean_tid, uid, db=db)
        except ThreadFileAccessError as ae:
            raise HTTPException(status_code=403, detail=str(ae)) from ae
        except ThreadFileLimitError as le:
            raise HTTPException(status_code=400, detail=str(le)) from le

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
        scope_type="thread" if clean_tid else "global",
        thread_id=clean_tid,
    )
    file_id = doc_metadata["id"]
    thread_file_meta: Optional[Dict[str, Any]] = None

    if clean_tid:
        try:
            from app.services.thread_file_service import attach_file_to_thread
            thread_file_meta = attach_file_to_thread(
                clean_tid,
                file_id,
                user_id=uid,
                db=db,
                auto_create_thread=True,
            )
        except Exception as tf_err:
            logger.warning(f"Failed to attach file {file_id} to thread {clean_tid}: {tf_err}")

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
        "scope_type": doc_metadata.get("scope_type", "global"),
        "thread_id": clean_tid,
        "thread_file": thread_file_meta,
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

    # Broadcast deleting event to SSE immediately so UI reflects 'deleting' state in real-time
    try:
        from app.services.file_event_bus import broadcast_file_event

        broadcast_file_event(
            {
                "file_id": str(doc_id),
                "task_type": "delete",
                "status": "deleting",
            }
        )
    except Exception as event_err:
        logger.debug(f"Failed to broadcast file deleting event for {doc_id}: {event_err}")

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


@router.get("/api/files/chunk/lookup")
async def lookup_file_chunk(
    file_id: Optional[str] = Query(None, description="UUIDv7 file_id or filename"),
    filename: Optional[str] = Query(None, description="Filename to match"),
    chunk_id: Optional[int] = Query(None, description="Exact chunk_id number"),
    chunk_index: Optional[int] = Query(None, description="Sequential chunk index"),
    citation_id: Optional[int] = Query(None, description="Citation pill index (1-based)"),
    scoped_file_ids: Optional[str] = Query(None, description="Comma-separated scoped UUIDv7 file_ids"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Lookup a specific document chunk or sequential passage by file_id / filename / chunk index / citation ID.
    Used by CitationInspectorModal to fetch and display the real chunk content when clicked.
    """
    uid = str(current_user["id"])
    role = current_user.get("role")

    # Sanitize parameter types (in case called programmatically or query string)
    safe_fid = file_id if isinstance(file_id, str) else None
    safe_fn = filename if isinstance(filename, str) else None
    safe_chunk_id = int(chunk_id) if isinstance(chunk_id, (int, str)) and str(chunk_id).isdigit() else None
    safe_chunk_idx = int(chunk_index) if isinstance(chunk_index, (int, str)) and str(chunk_index).isdigit() else None
    safe_citation_id = int(citation_id) if isinstance(citation_id, (int, str)) and str(citation_id).isdigit() else None
    safe_scoped = scoped_file_ids if isinstance(scoped_file_ids, str) else None

    # 1. Resolve file candidate
    target_file = None
    if safe_fid:
        clean_fid = safe_fid.strip()
        target_file = db.query(StorageFile).filter(
            (StorageFile.id == clean_fid) | (StorageFile.filename == clean_fid)
        ).first()

    if not target_file and safe_fn:
        clean_fn = safe_fn.strip()
        target_file = db.query(StorageFile).filter(StorageFile.filename == clean_fn).first()

    if not target_file and safe_scoped:
        s_ids = [s.strip() for s in safe_scoped.split(",") if s.strip()]
        if s_ids:
            target_file = db.query(StorageFile).filter(StorageFile.id.in_(s_ids)).first()

    if not target_file:
        # Fallback to most recent indexed file
        q = db.query(StorageFile)
        if role != "admin":
            q = q.filter((StorageFile.user_id == uid) | (StorageFile.user_id == "system"))
        target_file = (
            q.filter(StorageFile.status == "indexed")
            .order_by(StorageFile.created_at.desc())
            .first()
        )

    resolved_file_id = target_file.id if target_file else (safe_fid or "")
    resolved_filename = target_file.filename if target_file else (safe_fn or "Document")

    # 2. Query all chunks for this file from langchain_pg_embedding
    sql_query = text(
        """
        SELECT
            e.id,
            e.document,
            e.cmetadata
        FROM langchain_pg_embedding e
        JOIN langchain_pg_collection c ON e.collection_id = c.uuid
        WHERE c.name = 'documents'
          AND (
              e.cmetadata::jsonb ->> 'file_id' = :fid
              OR e.cmetadata::jsonb ->> 'unique_filename' = :fid
          )
        ORDER BY
            COALESCE(
                (e.cmetadata::jsonb ->> 'chunk_id')::int,
                (e.cmetadata::jsonb ->> 'chunk_index')::int,
                (e.cmetadata::jsonb ->> 'child_index')::int,
                0
            ) ASC,
            e.id ASC
        """
    )
    rows = db.execute(sql_query, {"fid": resolved_file_id}).fetchall()
    if not rows and resolved_filename:
        # Fallback for legacy documents indexed without file_id
        sql_fallback = text(
            """
            SELECT
                e.id,
                e.document,
                e.cmetadata
            FROM langchain_pg_embedding e
            JOIN langchain_pg_collection c ON e.collection_id = c.uuid
            WHERE c.name = 'documents'
              AND e.cmetadata::jsonb ->> 'filename' = :fname
              AND (e.cmetadata::jsonb ->> 'file_id' IS NULL OR e.cmetadata::jsonb ->> 'file_id' = '')
            ORDER BY
                COALESCE(
                    (e.cmetadata::jsonb ->> 'chunk_id')::int,
                    (e.cmetadata::jsonb ->> 'chunk_index')::int,
                    (e.cmetadata::jsonb ->> 'child_index')::int,
                    0
                ) ASC,
                e.id ASC
            """
        )
        rows = db.execute(sql_fallback, {"fname": resolved_filename}).fetchall()
    total_chunks = len(rows)

    target_idx = safe_chunk_id if safe_chunk_id is not None else safe_chunk_idx
    selected_row = None
    selected_index = 0

    if rows:
        # Try matching by explicit chunk_id in metadata
        if target_idx is not None:
            for i, r in enumerate(rows):
                meta = r[2] if isinstance(r[2], dict) else {}
                c_id = meta.get("chunk_id")
                c_idx = meta.get("chunk_index")
                if (c_id is not None and int(c_id) == target_idx) or (c_idx is not None and int(c_idx) == target_idx):
                    selected_row = r
                    selected_index = i
                    break

            # Fallback by 0-based or 1-based index in rows
            if selected_row is None:
                if 0 <= target_idx < len(rows):
                    selected_row = rows[target_idx]
                    selected_index = target_idx
                elif 1 <= target_idx <= len(rows):
                    selected_row = rows[target_idx - 1]
                    selected_index = target_idx - 1

        # If citation_id is given and still not selected
        if selected_row is None and safe_citation_id is not None:
            if 1 <= safe_citation_id <= len(rows):
                selected_row = rows[safe_citation_id - 1]
                selected_index = safe_citation_id - 1
            elif 0 <= safe_citation_id < len(rows):
                selected_row = rows[safe_citation_id]
                selected_index = safe_citation_id

        # Fallback to first row
        if selected_row is None:
            selected_row = rows[0]
            selected_index = 0

        doc_content = selected_row[1] or ""
        meta = selected_row[2] if isinstance(selected_row[2], dict) else {}
        parent_content = meta.get("parent_content")
        actual_chunk_id = meta.get("chunk_id", selected_index)

        return {
            "file_id": meta.get("file_id") or resolved_file_id,
            "filename": meta.get("filename") or resolved_filename,
            "chunk_index": int(actual_chunk_id) if actual_chunk_id is not None else selected_index,
            "total_chunks": total_chunks,
            "content": doc_content,
            "parent_content": parent_content,
            "metadata": meta,
        }

    # If no rows found in vector store, fallback to StorageFile text extraction
    fallback_text = ""
    if target_file:
        meta_dict = (
            target_file.extracted_metadata
            if isinstance(target_file.extracted_metadata, dict)
            else {}
        )
        fallback_text = (
            meta_dict.get("extracted_text")
            or meta_dict.get("content_preview")
            or getattr(target_file, "ocr_text", None)
            or ""
        )

    if fallback_text:
        chunk_size = 1200
        slices = [
            fallback_text[i : i + chunk_size].strip()
            for i in range(0, len(fallback_text), chunk_size)
            if fallback_text[i : i + chunk_size].strip()
        ]
        s_idx = max(0, min(target_idx or 0, len(slices) - 1)) if slices else 0
        return {
            "file_id": resolved_file_id,
            "filename": resolved_filename,
            "chunk_index": s_idx,
            "total_chunks": len(slices) or 1,
            "content": slices[s_idx] if slices else fallback_text[:1200],
            "parent_content": fallback_text[:3000] if len(fallback_text) > 1200 else None,
            "metadata": {"fallback": True},
        }

    raise HTTPException(status_code=404, detail="No chunks found for the specified file.")


@router.get("/api/files/{file_id}/chunks/{chunk_index}")
async def get_specific_file_chunk(
    file_id: str,
    chunk_index: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Direct lookup for a specific chunk index of a file_id."""
    return await lookup_file_chunk(
        file_id=file_id,
        chunk_index=chunk_index,
        current_user=current_user,
        db=db,
    )


@router.get("/api/files/{file_id}/chunks", response_model=DocumentChunkListResponse)
async def list_file_chunks(
    file_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all sequential chunks and metadata for a specific document file."""
    uid = str(current_user["id"])
    role = current_user.get("role")

    clean_fid = file_id.strip()
    target_file = db.query(StorageFile).filter(
        (StorageFile.id == clean_fid) | (StorageFile.filename == clean_fid)
    ).first()

    if not target_file:
        raise HTTPException(status_code=404, detail="File not found")

    if role != "admin" and str(target_file.user_id) != uid and target_file.user_id != "system":
        raise HTTPException(
            status_code=403,
            detail="Access denied: You do not have permission to view chunks for this file.",
        )

    sql_query = text(
        """
        SELECT
            e.id,
            e.document,
            e.cmetadata
        FROM langchain_pg_embedding e
        JOIN langchain_pg_collection c ON e.collection_id = c.uuid
        WHERE c.name = 'documents'
          AND (
              e.cmetadata::jsonb ->> 'file_id' = :fid
              OR e.cmetadata::jsonb ->> 'unique_filename' = :fid
          )
        ORDER BY
            COALESCE(
                (e.cmetadata::jsonb ->> 'chunk_id')::int,
                (e.cmetadata::jsonb ->> 'chunk_index')::int,
                (e.cmetadata::jsonb ->> 'child_index')::int,
                0
            ) ASC,
            e.id ASC
        """
    )
    rows = db.execute(sql_query, {"fid": target_file.id}).fetchall()
    if not rows and target_file.filename:
        sql_fallback = text(
            """
            SELECT
                e.id,
                e.document,
                e.cmetadata
            FROM langchain_pg_embedding e
            JOIN langchain_pg_collection c ON e.collection_id = c.uuid
            WHERE c.name = 'documents'
              AND e.cmetadata::jsonb ->> 'filename' = :fname
              AND (e.cmetadata::jsonb ->> 'file_id' IS NULL OR e.cmetadata::jsonb ->> 'file_id' = '')
            ORDER BY
                COALESCE(
                    (e.cmetadata::jsonb ->> 'chunk_id')::int,
                    (e.cmetadata::jsonb ->> 'chunk_index')::int,
                    (e.cmetadata::jsonb ->> 'child_index')::int,
                    0
                ) ASC,
                e.id ASC
            """
        )
        rows = db.execute(sql_fallback, {"fname": target_file.filename}).fetchall()

    chunks = []
    if rows:
        for idx, r in enumerate(rows):
            meta = r[2] if isinstance(r[2], dict) else {}
            c_idx = meta.get("chunk_id") if meta.get("chunk_id") is not None else meta.get("chunk_index")
            if c_idx is None:
                c_idx = idx
            chunks.append(
                ChunkItemResponse(
                    id=str(r[0]),
                    chunk_index=int(c_idx),
                    content=r[1] or "",
                    parent_content=meta.get("parent_content"),
                    metadata=meta,
                )
            )

    return DocumentChunkListResponse(
        file_id=target_file.id,
        filename=target_file.filename,
        total_chunks=len(chunks),
        chunks=chunks,
    )


@router.put("/api/files/{file_id}/chunks/{chunk_id}", response_model=UpdateChunkResponse)
async def update_file_chunk(
    file_id: str,
    chunk_id: str,
    payload: UpdateChunkRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Update text content of a specific chunk.
    Re-computes embedding vector and updates langchain_pg_embedding synchronously.
    """
    import asyncio
    import json
    from datetime import datetime, timezone
    from app.services.registry import get_services

    uid = str(current_user["id"])
    role = current_user.get("role")

    clean_fid = file_id.strip()
    target_file = db.query(StorageFile).filter(
        (StorageFile.id == clean_fid) | (StorageFile.filename == clean_fid)
    ).first()

    if not target_file:
        raise HTTPException(status_code=404, detail="File not found")

    if role != "admin" and str(target_file.user_id) != uid and target_file.user_id != "system":
        raise HTTPException(
            status_code=403,
            detail="Access denied: You do not have permission to edit this file.",
        )

    # Find the specific chunk row
    find_sql = text(
        """
        SELECT
            e.id,
            e.document,
            e.cmetadata,
            e.collection_id
        FROM langchain_pg_embedding e
        JOIN langchain_pg_collection c ON e.collection_id = c.uuid
        WHERE e.id = :cid
          AND c.name = 'documents'
          AND (
              e.cmetadata::jsonb ->> 'file_id' = :fid
              OR e.cmetadata::jsonb ->> 'unique_filename' = :fid
          )
        """
    )
    row = db.execute(
        find_sql,
        {
            "cid": chunk_id.strip(),
            "fid": target_file.id,
        },
    ).fetchone()

    if not row and target_file.filename:
        fallback_find = text(
            """
            SELECT
                e.id,
                e.document,
                e.cmetadata,
                e.collection_id
            FROM langchain_pg_embedding e
            JOIN langchain_pg_collection c ON e.collection_id = c.uuid
            WHERE e.id = :cid
              AND c.name = 'documents'
              AND e.cmetadata::jsonb ->> 'filename' = :fname
              AND (e.cmetadata::jsonb ->> 'file_id' IS NULL OR e.cmetadata::jsonb ->> 'file_id' = '')
            """
        )
        row = db.execute(
            fallback_find,
            {
                "cid": chunk_id.strip(),
                "fname": target_file.filename,
            },
        ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Chunk not found for this file.")

    new_text = payload.content.strip()
    if not new_text:
        raise HTTPException(status_code=400, detail="Chunk content cannot be empty.")

    services = get_services()
    try:
        new_embeddings = await asyncio.to_thread(services.embeddings.embed_documents, [new_text])
        new_vector = new_embeddings[0]
    except Exception as emb_err:
        logger.error(f"Failed to compute embedding for updated chunk {chunk_id}: {emb_err}")
        raise HTTPException(status_code=500, detail=f"Failed to generate embedding: {emb_err}")

    # Prepare updated metadata
    meta = dict(row[2]) if isinstance(row[2], dict) else {}
    meta["char_count"] = len(new_text)
    meta["user_edited"] = True
    meta["updated_at"] = datetime.now(timezone.utc).isoformat()

    # Update database
    update_sql = text(
        """
        UPDATE langchain_pg_embedding
        SET document = :doc,
            embedding = CAST(:emb AS vector),
            cmetadata = CAST(:meta AS json)
        WHERE id = :cid
        """
    )
    db.execute(
        update_sql,
        {
            "cid": str(row[0]),
            "doc": new_text,
            "emb": str(new_vector),
            "meta": json.dumps(meta),
        },
    )
    db.commit()

    # Invalidate semantic cache
    try:
        from app.services.cache_service import get_cache_service

        get_cache_service().invalidate()
    except Exception as cache_err:
        logger.debug(f"Cache invalidation note: {cache_err}")

    c_idx = meta.get("chunk_id") if meta.get("chunk_id") is not None else meta.get("chunk_index")
    chunk_index = int(c_idx) if c_idx is not None else 0

    return UpdateChunkResponse(
        status="success",
        message="Chunk content and vector embedding updated successfully.",
        chunk=ChunkItemResponse(
            id=str(row[0]),
            chunk_index=chunk_index,
            content=new_text,
            parent_content=meta.get("parent_content"),
            metadata=meta,
        ),
    )


