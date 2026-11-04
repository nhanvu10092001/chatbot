"""FastAPI router endpoints for document uploads and listings."""

import logging
from typing import List
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.schemas.document import (
    DocumentResponse,
    DocumentUploadResponse,
    DocumentDeleteResponse,
)
from app.services.file_storage import upload_file_to_minio
from app.services.document_service import (
    save_document_metadata,
    list_documents,
    update_document_status,
)
from app.services.mq_producer_service import get_mq_producer

logger = logging.getLogger("BE.routers.document_router")

router = APIRouter()


@router.get("/api/documents", response_model=List[DocumentResponse])
async def get_documents(db: Session = Depends(get_db)):
    logger.info("Listing all documents...")
    return list_documents(db=db)


MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx"}


@router.post("/api/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename = file.filename
    logger.info(f"Received file upload request: {filename}")

    if not any(filename.lower().endswith(ext) for ext in ALLOWED_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"File extension not allowed. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    file_bytes = await file.read()

    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds {MAX_FILE_SIZE / (1024 * 1024):.0f}MB limit.",
        )

    # 1. Upload to MinIO
    minio_key = upload_file_to_minio(file_bytes, filename)

    # 2. Save metadata (status = pending)
    doc_metadata = save_document_metadata(filename, minio_key, db=db)

    # 3. Dispatch indexing task via Kafka (replaces BackgroundTasks)
    correlation_id = get_mq_producer().send_index_task(
        doc_id=doc_metadata["id"],
        minio_key=minio_key,
        filename=filename,
    )
    logger.info(
        f"Index task dispatched for doc {doc_metadata['id']} "
        f"(cid={correlation_id})"
    )

    return {
        "status": "success",
        "message": "File uploaded. Indexing dispatched to worker queue.",
        "document": doc_metadata,
    }


@router.delete(
    "/api/documents/{doc_id}",
    response_model=DocumentDeleteResponse,
    status_code=202,
)
async def delete_uploaded_document(doc_id: int, db: Session = Depends(get_db)):
    logger.info(f"Received request to delete document: {doc_id}")
    from app.models import Document

    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(
            status_code=404,
            detail=f"Document with ID {doc_id} not found.",
        )

    # Mark as "deleting" immediately
    update_document_status(doc_id, "deleting", db=db)

    # Dispatch async deletion via Kafka
    correlation_id = get_mq_producer().send_delete_task(
        doc_id=doc_id,
        filename=doc.filename,
        minio_key=doc.minio_key,
    )
    logger.info(
        f"Delete task dispatched for doc {doc_id} (cid={correlation_id})"
    )

    return {
        "status": "accepted",
        "message": f"Document {doc_id} deletion dispatched to worker queue.",
    }
