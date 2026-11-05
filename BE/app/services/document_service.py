"""Database helper services for unified file and document management (UUIDv7 IDs, Multi-Tenant user_id)."""

from datetime import datetime, timezone
import logging
import mimetypes
import os
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import StorageFile
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.services.document_service")

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tiff", ".tif"}
SPREADSHEET_EXTENSIONS = {".csv", ".xlsx", ".xls"}
PRESENTATION_EXTENSIONS = {".pptx", ".ppt"}
CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs",
    ".cpp", ".c", ".h", ".hpp", ".cs", ".rb", ".php", ".sql",
    ".sh", ".yaml", ".yml", ".json", ".toml",
}
DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".md", ".docx", ".doc"}

ALL_ALLOWED_EXTENSIONS = (
    DOCUMENT_EXTENSIONS
    | IMAGE_EXTENSIONS
    | CODE_EXTENSIONS
    | SPREADSHEET_EXTENSIONS
    | PRESENTATION_EXTENSIONS
)

_FALLBACK_FILES: Dict[str, Dict[str, Any]] = {}


def classify_file(filename: str) -> tuple[str, str, str]:
    """Return (file_type, mime_type, extension) for a given filename."""
    ext = os.path.splitext(filename or "")[1].lower()
    mime, _ = mimetypes.guess_type(filename or "")
    if not mime:
        mime_map = {
            ".md": "text/markdown",
            ".ts": "text/typescript",
            ".tsx": "text/typescript",
            ".jsx": "text/javascript",
            ".py": "text/x-python",
            ".yaml": "text/yaml",
            ".yml": "text/yaml",
            ".toml": "text/plain",
            ".webp": "image/webp",
        }
        mime = mime_map.get(ext, "application/octet-stream")

    if ext in IMAGE_EXTENSIONS:
        file_type = "image"
    elif ext in SPREADSHEET_EXTENSIONS:
        file_type = "spreadsheet"
    elif ext in PRESENTATION_EXTENSIONS:
        file_type = "presentation"
    elif ext in CODE_EXTENSIONS:
        file_type = "code"
    else:
        file_type = "document"

    return file_type, mime, ext


def _get_session(db: Optional[Session]) -> tuple[Session, bool]:
    if db is not None:
        return db, False
    return SessionLocal(), True


def serialize_file(f: StorageFile) -> Dict[str, Any]:
    """Convert a StorageFile ORM row into a response dictionary."""
    fid = str(f.id)
    ftype = f.file_type or "document"
    has_thumb = bool(f.thumbnail_key or ftype == "image")
    return {
        "id": fid,
        "user_id": getattr(f, "user_id", None),
        "filename": f.filename,
        "file_type": ftype,
        "mime_type": f.mime_type or "application/octet-stream",
        "extension": f.extension or os.path.splitext(f.filename or "")[1].lower(),
        "file_size": f.file_size or 0,
        "minio_key": f.minio_key,
        "thumbnail_key": f.thumbnail_key,
        "thumbnail_url": f"/api/files/{fid}/thumbnail" if has_thumb else None,
        "content_url": f"/api/files/{fid}/content",
        "status": f.status,
        "chunk_count": f.chunk_count or 0,
        "entity_count": f.chunk_count or 0,
        "relationship_count": 0,
        "width": f.width,
        "height": f.height,
        "caption": f.caption,
        "ocr_text": f.ocr_text,
        "extracted_metadata": f.extracted_metadata or {},
        "created_at": f.created_at.isoformat() if f.created_at else "",
        "updated_at": f.updated_at.isoformat() if f.updated_at else None,
    }


def save_document_metadata(
    filename: str,
    minio_key: str,
    file_id: Optional[str] = None,
    file_size: int = 0,
    file_type: Optional[str] = None,
    mime_type: Optional[str] = None,
    user_id: Optional[str] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    thumbnail_key: Optional[str] = None,
    caption: Optional[str] = None,
    ocr_text: Optional[str] = None,
    extracted_metadata: Optional[Dict[str, Any]] = None,
    status: str = "pending",
    chunk_count: int = 0,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """Saves initial file metadata to Postgres using UUIDv7 primary key and owner user_id."""
    inferred_type, inferred_mime, ext = classify_file(filename)
    uid = file_id or uuid7_str()
    resolved_type = file_type or inferred_type
    resolved_mime = mime_type or inferred_mime
    meta = dict(extracted_metadata or {})
    try:
        db, owns = _get_session(db)
        try:
            doc = StorageFile(
                id=uid,
                user_id=user_id,
                filename=filename,
                file_type=resolved_type,
                mime_type=resolved_mime,
                extension=ext,
                file_size=file_size,
                minio_key=minio_key,
                thumbnail_key=thumbnail_key,
                width=width,
                height=height,
                caption=caption,
                ocr_text=ocr_text,
                status=status,
                chunk_count=chunk_count,
                extracted_metadata=meta,
            )
            db.add(doc)
            db.commit()
            db.refresh(doc)
            res = serialize_file(doc)
            _FALLBACK_FILES[uid] = res
            return res
        finally:
            if owns:
                db.close()
    except Exception as e:
        logger.debug(f"save_document_metadata using memory fallback: {e}")
        now_iso = datetime.now(timezone.utc).isoformat()
        has_thumb = bool(thumbnail_key or resolved_type == "image")
        res = {
            "id": uid,
            "user_id": user_id,
            "filename": filename,
            "file_type": resolved_type,
            "mime_type": resolved_mime,
            "extension": ext,
            "file_size": file_size,
            "minio_key": minio_key,
            "thumbnail_key": thumbnail_key,
            "thumbnail_url": f"/api/files/{uid}/thumbnail" if has_thumb else None,
            "content_url": f"/api/files/{uid}/content",
            "status": status,
            "chunk_count": chunk_count,
            "entity_count": chunk_count,
            "relationship_count": 0,
            "width": width,
            "height": height,
            "caption": caption,
            "ocr_text": ocr_text,
            "extracted_metadata": meta,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        _FALLBACK_FILES[uid] = res
        return res


def update_document_status(
    doc_id: str,
    status: str,
    chunk_count: Optional[int] = None,
    extras: Optional[Dict[str, Any]] = None,
    db: Optional[Session] = None,
) -> None:
    """Updates the status, chunk count, and extracted metadata of a file by UUIDv7."""
    try:
        db, owns = _get_session(db)
        try:
            doc = db.query(StorageFile).filter(StorageFile.id == str(doc_id)).first()
            if doc:
                doc.status = status
                if chunk_count is not None and (chunk_count > 0 or status == "indexed"):
                    doc.chunk_count = int(chunk_count)
                if extras and isinstance(extras, dict):
                    if "width" in extras and extras["width"] is not None:
                        doc.width = int(extras["width"])
                    if "height" in extras and extras["height"] is not None:
                        doc.height = int(extras["height"])
                    if "thumbnail_key" in extras and extras["thumbnail_key"]:
                        doc.thumbnail_key = str(extras["thumbnail_key"])
                    if "caption" in extras and extras["caption"] is not None:
                        doc.caption = str(extras["caption"])
                    if "ocr_text" in extras and extras["ocr_text"] is not None:
                        doc.ocr_text = str(extras["ocr_text"])
                    meta = dict(doc.extracted_metadata or {})
                    if status == "indexed":
                        meta.pop("last_error", None)
                        meta.pop("is_scanned", None)
                    for k, v in extras.items():
                        if k not in ("width", "height", "thumbnail_key", "caption", "ocr_text"):
                            meta[k] = v
                    doc.extracted_metadata = meta
                db.commit()
        finally:
            if owns:
                db.close()
    except Exception:
        if str(doc_id) in _FALLBACK_FILES:
            _FALLBACK_FILES[str(doc_id)]["status"] = status


def get_file_by_id(
    file_id: str,
    user_id: Optional[str] = None,
    db: Optional[Session] = None,
) -> Optional[Dict[str, Any]]:
    """Retrieve a single file dictionary by UUIDv7, strictly scoped by user_id when provided."""
    try:
        db, owns = _get_session(db)
        try:
            q = db.query(StorageFile).filter(StorageFile.id == str(file_id))
            if user_id:
                q = q.filter(StorageFile.user_id == str(user_id))
            doc = q.first()
            return serialize_file(doc) if doc else None
        finally:
            if owns:
                db.close()
    except Exception:
        fb = _FALLBACK_FILES.get(str(file_id))
        if fb and (not user_id or fb.get("user_id") == str(user_id)):
            return fb
        return None


def list_documents(
    file_type: Optional[str] = None,
    status: Optional[str] = None,
    file_ids: Optional[List[str]] = None,
    user_id: Optional[str] = None,
    db: Optional[Session] = None,
) -> List[Dict[str, Any]]:
    """Lists uploaded files from Postgres with optional filtering and user_id scoping."""
    try:
        db, owns = _get_session(db)
        try:
            query = db.query(StorageFile)
            if user_id:
                query = query.filter(StorageFile.user_id == str(user_id))
            if file_type:
                query = query.filter(StorageFile.file_type == file_type.strip().lower())
            if status:
                query = query.filter(StorageFile.status == status.strip().lower())
            if file_ids:
                clean_ids = [str(fid).strip() for fid in file_ids if fid]
                if clean_ids:
                    query = query.filter(StorageFile.id.in_(clean_ids))
            docs = query.order_by(StorageFile.created_at.desc()).all()
            return [serialize_file(d) for d in docs]
        finally:
            if owns:
                db.close()
    except Exception:
        items = list(_FALLBACK_FILES.values())
        if user_id:
            items = [d for d in items if d.get("user_id") == str(user_id)]
        if file_type:
            items = [d for d in items if d.get("file_type") == file_type.strip().lower()]
        if status:
            items = [d for d in items if d.get("status") == status.strip().lower()]
        if file_ids:
            clean_set = {str(fid).strip() for fid in file_ids if fid}
            items = [d for d in items if d["id"] in clean_set]
        return items
