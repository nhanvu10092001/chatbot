"""Database helper services for document management."""

import logging
from typing import List, Dict, Any, Optional

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import Document

logger = logging.getLogger("BE.services.document_service")


def _get_session(db: Optional[Session]) -> tuple[Session, bool]:
    if db is not None:
        return db, False
    return SessionLocal(), True


def save_document_metadata(
    filename: str, minio_key: str, db: Optional[Session] = None
) -> Dict[str, Any]:
    """Saves initial document metadata to Postgres."""
    db, owns = _get_session(db)
    try:
        doc = Document(filename=filename, minio_key=minio_key, status="pending")
        db.add(doc)
        db.commit()
        db.refresh(doc)
        return {
            "id": doc.id,
            "filename": doc.filename,
            "minio_key": doc.minio_key,
            "status": doc.status,
            "created_at": doc.created_at.isoformat(),
        }
    finally:
        if owns:
            db.close()


def update_document_status(
    doc_id: int, status: str, chunk_count: int = 0, db: Optional[Session] = None
) -> None:
    """Updates the status and statistics of a document."""
    db, owns = _get_session(db)
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.status = status
            if chunk_count > 0:
                doc.entity_count = chunk_count
            db.commit()
    finally:
        if owns:
            db.close()


def list_documents(db: Optional[Session] = None) -> List[Dict[str, Any]]:
    """Lists all uploaded documents from Postgres."""
    db, owns = _get_session(db)
    try:
        docs = db.query(Document).order_by(Document.created_at.desc()).all()
        return [
            {
                "id": d.id,
                "filename": d.filename,
                "minio_key": d.minio_key,
                "status": d.status,
                "entity_count": d.entity_count,
                "relationship_count": d.relationship_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ]
    finally:
        if owns:
            db.close()
