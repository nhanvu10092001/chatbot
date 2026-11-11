"""MinIO object storage client and helper operations for unified file & image storage."""

import logging
import threading
from datetime import datetime
from typing import Optional

from app.config import settings
from app.const import BINARY_CONTAINER_EXTENSIONS, IMAGE_EXTENSIONS
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.services.file_storage")

_s3_client = None
_lock = threading.Lock()
_MEMORY_OBJECTS: dict[str, bytes] = {}


def _get_s3_client():
    """Lazily initialize and return the S3 client for MinIO."""
    global _s3_client
    if _s3_client is not None:
        return _s3_client
    with _lock:
        if _s3_client is not None:
            return _s3_client

        import boto3
        from botocore.client import Config

        endpoint = str(settings.minio_endpoint or "").strip()
        is_secure = getattr(settings, "minio_secure", False) or endpoint.startswith("https://")
        _protocol = "https" if is_secure else "http"
        clean_endpoint = endpoint.replace("http://", "").replace("https://", "")
        _s3_client = boto3.client(
            "s3",
            endpoint_url=f"{_protocol}://{clean_endpoint}",
            aws_access_key_id=settings.minio_access_key,
            aws_secret_access_key=settings.minio_secret_key,
            config=Config(signature_version="s3v4", connect_timeout=1, read_timeout=2),
            region_name="us-east-1",
        )
        return _s3_client


def init_minio():
    """Checks and creates MinIO bucket if it does not exist."""
    logger.info(f"Checking MinIO bucket '{settings.minio_bucket}'...")
    try:
        client = _get_s3_client()
        try:
            client.head_bucket(Bucket=settings.minio_bucket)
            logger.info(f"MinIO bucket '{settings.minio_bucket}' already exists.")
        except Exception:
            logger.info(f"Creating MinIO bucket '{settings.minio_bucket}'...")
            client.create_bucket(Bucket=settings.minio_bucket)
            logger.info(f"MinIO bucket '{settings.minio_bucket}' created.")
    except Exception as e:
        logger.warning(f"MinIO unavailable during init ({e}); using in-memory object fallback.")


def upload_file_to_minio(
    file_bytes: bytes,
    filename: str,
    file_id: Optional[str] = None,
    content_type: str = "application/octet-stream",
    prefix: str = "files",
) -> str:
    """Uploads file content to MinIO using UUIDv7 prefix and returns the unique MinIO object key.

    Raises on MinIO failure so that callers (upload endpoints) never dispatch a Kafka
    indexing task for a file that was never actually persisted to object storage.
    """
    uid = file_id or uuid7_str()
    safe_name = (filename or "file").replace("/", "_")
    minio_key = f"{prefix}/{uid}_{safe_name}"

    client = _get_s3_client()
    client.put_object(
        Bucket=settings.minio_bucket,
        Key=minio_key,
        Body=file_bytes,
        ContentType=content_type,
    )
    logger.info(f"Uploaded '{filename}' to MinIO as '{minio_key}'.")
    # Cache in memory after a confirmed successful upload (used by same-process reads only).
    _MEMORY_OBJECTS[minio_key] = file_bytes
    return minio_key


def upload_raw_key_to_minio(
    file_bytes: bytes,
    minio_key: str,
    content_type: str = "application/octet-stream",
) -> str:
    """Uploads bytes to an exact MinIO key (e.g. thumbnails/{file_id}_thumb.jpg) with in-memory fallback."""
    _MEMORY_OBJECTS[minio_key] = file_bytes
    try:
        client = _get_s3_client()
        client.put_object(
            Bucket=settings.minio_bucket,
            Key=minio_key,
            Body=file_bytes,
            ContentType=content_type,
        )
    except Exception as e:
        logger.warning(f"MinIO put_object failed for '{minio_key}' ({e}); stored in _MEMORY_OBJECTS.")
    return minio_key


def upload_chat_temp_image(
    file_bytes: bytes,
    filename: str,
    content_type: str = "image/jpeg",
) -> str:
    """Upload a temporary chat attachment for direct agent analysis or similarity search."""
    uid = uuid7_str()
    safe_name = (filename or "image.jpg").replace("/", "_")
    minio_key = f"chat-temp/{uid}_{safe_name}"
    _MEMORY_OBJECTS[minio_key] = file_bytes
    try:
        client = _get_s3_client()
        client.put_object(
            Bucket=settings.minio_bucket,
            Key=minio_key,
            Body=file_bytes,
            ContentType=content_type,
        )
        logger.info(f"Uploaded chat temp attachment '{filename}' as '{minio_key}'.")
    except Exception as e:
        logger.warning(f"MinIO put_object failed for '{minio_key}' ({e}); stored in _MEMORY_OBJECTS.")
    return minio_key


def get_file_from_minio(minio_key: str) -> bytes:
    """Retrieves file content from MinIO (with fallback to in-memory object store)."""
    try:
        client = _get_s3_client()
        response = client.get_object(Bucket=settings.minio_bucket, Key=minio_key)
        data = response["Body"].read()
        _MEMORY_OBJECTS[minio_key] = data
        return data
    except Exception as e:
        if minio_key in _MEMORY_OBJECTS:
            return _MEMORY_OBJECTS[minio_key]
        raise e


def delete_file_from_minio(minio_key: str) -> None:
    """Deletes a file from MinIO and in-memory object store."""
    if not minio_key:
        return
    _MEMORY_OBJECTS.pop(minio_key, None)
    try:
        client = _get_s3_client()
        client.delete_object(Bucket=settings.minio_bucket, Key=minio_key)
        logger.info(f"Deleted '{minio_key}' from MinIO.")
    except Exception as e:
        logger.warning(f"Failed to delete '{minio_key}' from MinIO: {e}")


def extract_image_metadata_and_thumbnail(
    file_bytes: bytes,
    file_id: str,
) -> tuple[dict, Optional[str]]:
    """Synchronously extract image dimensions/format and upload a 300x300 JPEG thumbnail."""
    import io
    meta: dict = {
        "width": None,
        "height": None,
        "format": None,
        "color_mode": None,
    }
    thumbnail_key: Optional[str] = None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(file_bytes)) as img:
            meta["width"], meta["height"] = img.size
            meta["format"] = img.format or "IMAGE"
            meta["color_mode"] = img.mode

            thumb = img.copy()
            if thumb.mode not in ("RGB", "L"):
                thumb = thumb.convert("RGB")
            thumb.thumbnail((300, 300))
            buf = io.BytesIO()
            thumb.save(buf, format="JPEG", quality=85)
            thumb_bytes = buf.getvalue()

            thumbnail_key = f"thumbnails/{file_id}_thumb.jpg"
            upload_raw_key_to_minio(thumb_bytes, thumbnail_key, content_type="image/jpeg")
    except Exception as e:
        logger.warning(f"Synchronous image metadata/thumbnail extraction warning for {file_id}: {e}")

    return meta, thumbnail_key


def extract_file_text_preview_sync(
    file_bytes: bytes,
    filename: str,
    file_type: str,
    ext: str,
) -> dict:
    """Synchronously extract text content and structured metadata for non-image files at upload time."""
    import io
    extracted_text = ""
    meta: dict = {
        "format": (ext.lstrip(".").upper() if ext else file_type.upper()),
        "file_type": file_type,
    }

    try:
        if ext == ".pdf":
            try:
                import fitz
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                meta["page_count"] = len(doc)
                pages_text = []
                for idx, page in enumerate(doc):
                    t = page.get_text("text").strip()
                    if t:
                        pages_text.append(f"[Page {idx + 1}]\n{t}")
                doc.close()
                extracted_text = "\n\n".join(pages_text)
            except Exception as pdf_err:
                logger.debug(f"PyMuPDF sync preview fallback for {filename}: {pdf_err}")

        elif ext in (".docx", ".doc"):
            try:
                import docx
                d = docx.Document(io.BytesIO(file_bytes))
                paras = [p.text.strip() for p in d.paragraphs if p.text and p.text.strip()]
                for table in d.tables:
                    for row in table.rows:
                        cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                        if cells:
                            paras.append(" | ".join(cells))
                extracted_text = "\n\n".join(paras)
                meta["paragraph_count"] = len(paras)
            except Exception as docx_err:
                logger.debug(f"python-docx sync preview fallback for {filename}: {docx_err}")

        elif ext in (".xlsx", ".xls"):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
                meta["sheet_names"] = list(wb.sheetnames)
                sheet_blocks = []
                for sname in wb.sheetnames:
                    ws = wb[sname]
                    rows_txt = [f"### Sheet: {sname}"]
                    for r_idx, row in enumerate(ws.iter_rows(values_only=True)):
                        if r_idx >= 500:
                            break
                        vals = [str(v) if v is not None else "" for v in row]
                        if any(vals):
                            rows_txt.append(" | ".join(vals))
                    sheet_blocks.append("\n".join(rows_txt))
                wb.close()
                extracted_text = "\n\n".join(sheet_blocks)
            except Exception as xlsx_err:
                logger.debug(f"openpyxl sync preview fallback for {filename}: {xlsx_err}")

        elif ext in (".pptx", ".ppt"):
            try:
                from pptx import Presentation
                prs = Presentation(io.BytesIO(file_bytes))
                meta["slide_count"] = len(prs.slides)
                slide_blocks = []
                for s_idx, slide in enumerate(prs.slides, 1):
                    texts = [f"### Slide {s_idx}"]
                    for shape in slide.shapes:
                        if hasattr(shape, "text") and shape.text and shape.text.strip():
                            texts.append(shape.text.strip())
                    slide_blocks.append("\n".join(texts))
                extracted_text = "\n\n".join(slide_blocks)
            except Exception as pptx_err:
                logger.debug(f"python-pptx sync preview fallback for {filename}: {pptx_err}")

        if not extracted_text and ext not in BINARY_CONTAINER_EXTENSIONS:
            # Plaintext / Markdown / CSV / JSON / YAML / Code decode
            try:
                extracted_text = file_bytes.decode("utf-8")
            except UnicodeDecodeError:
                extracted_text = file_bytes.decode("latin-1", errors="ignore")
            # Strip null bytes so PostgreSQL JSONB never rejects binary characters
            extracted_text = extracted_text.replace("\x00", "")
            lines = extracted_text.splitlines()
            meta["line_count"] = len(lines)

        clean_text = extracted_text.replace("\x00", "").strip()
        if clean_text:
            meta["content_preview"] = clean_text[:2500]
            meta["extracted_text"] = clean_text[:80000]
            meta["char_count"] = len(clean_text)
        elif ext == ".pdf":
            meta["is_scanned"] = True
            meta["char_count"] = 0
    except Exception as e:
        logger.warning(f"Sync text preview extraction warning for {filename}: {e}")

    return meta
