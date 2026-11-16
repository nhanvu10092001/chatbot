"""Unified file & image indexing consumer worker (UUIDv7 file_id)."""

import base64
import io
import json
import logging
import os
import signal
import sys
import uuid
from typing import Any, Dict, List, Optional

from PIL import ExifTags, Image as PILImage

# Ensure project packages are importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "BE"))

from mq import create_consumer
from workers.base_worker import BaseWorker, TaskCancelledException
from workers.worker_config import worker_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("workers.index")

THUMBNAIL_SIZE = (300, 300)
CLIP_COLLECTION = "images"


class IndexWorker(BaseWorker):
    """Consumes index tasks:
    - Documents / Code / Spreadsheets / Presentations: extract all text & structure → chunk → embed → PGVector
    - Images: extract EXIF & dimensions → generate 300x300 thumbnail → CLIP ViT-L-14 visual embedding → Vision Auto-Captioning → OCR extraction → dual-index into PGVector (`images` + `documents`)
    """

    def __init__(self, consumer):
        super().__init__(consumer, topic_name=worker_settings.mq_index_topic)
        self._services = None
        self._s3_client = None

    def _get_services(self):
        """Lazy-init RAG services (heavy, only once per process)."""
        if self._services is None:
            from app.services.registry import _initialize_services

            logger.info("Initializing RAG services for index worker...")
            self._services = _initialize_services()
            logger.info("RAG services initialized.")
        return self._services

    def _get_s3_client(self):
        if self._s3_client is None:
            import boto3
            from botocore.client import Config

            protocol = "https" if worker_settings.minio_secure else "http"
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=f"{protocol}://{worker_settings.minio_endpoint}",
                aws_access_key_id=worker_settings.minio_access_key,
                aws_secret_access_key=worker_settings.minio_secret_key,
                config=Config(signature_version="s3v4"),
                region_name="us-east-1",
            )
        return self._s3_client

    def _get_file_db_status(self, file_id: str) -> Optional[str]:
        """Fetch current file status from DB.
        Returns the status string ('processing', 'deleting', etc.) if found,
        '__not_found__' if the record does not exist in DB,
        or None if DB could not be reached.
        """
        if not file_id:
            return None
        try:
            from app.database import SessionLocal
            from app.models import StorageFile

            with SessionLocal() as db:
                f = db.query(StorageFile).filter(StorageFile.id == str(file_id)).first()
                if f:
                    return getattr(f, "status", None)
                return "__not_found__"
        except Exception as e:
            logger.debug(f"Could not verify file status from DB for {file_id}: {e}")
            return None

    def _is_file_cancelled_or_deleted(self, file_id: str) -> bool:
        """Check if file has been deleted or marked for deletion in DB."""
        status = self._get_file_db_status(file_id)
        return status in ("deleting", "deleted", "__not_found__")

    def check_cancellation(self, file_id: str):
        """Raise TaskCancelledException if the file was deleted or marked for deletion in DB."""
        if self._is_file_cancelled_or_deleted(file_id):
            logger.info(f"Cancellation detected for file {file_id}: aborting indexing immediately.")
            raise TaskCancelledException(
                f"Indexing task for file {file_id} was cancelled because file is deleted or being deleted."
            )

    def should_skip(self, data: dict) -> bool:
        """Skip indexing task if the document was already deleted/cancelled or already indexed."""
        doc_id = str(data.get("doc_id", ""))
        status = self._get_file_db_status(doc_id)
        if status in ("deleting", "deleted", "__not_found__"):
            logger.info(
                f"Skipping task for doc_id={doc_id} because file status is '{status}'."
            )
            return True
        if status == "indexed":
            logger.info(
                f"Skipping task for doc_id={doc_id} because file is already indexed in DB."
            )
            return True
        return False

    def _get_file_from_minio(self, minio_key: str) -> Optional[bytes]:
        """Fetch file bytes from MinIO. Returns None if object does not exist."""
        try:
            response = self._get_s3_client().get_object(
                Bucket=worker_settings.minio_bucket, Key=minio_key
            )
            return response["Body"].read()
        except Exception as e:
            from botocore.exceptions import ClientError
            if isinstance(e, ClientError):
                error_code = e.response.get("Error", {}).get("Code")
                if error_code in ("NoSuchKey", "404"):
                    logger.warning(
                        f"Object '{minio_key}' does not exist in MinIO (bucket='{worker_settings.minio_bucket}'): {e}"
                    )
                    return None
            elif "NoSuchKey" in str(e) or "does not exist" in str(e).lower():
                logger.warning(
                    f"Object '{minio_key}' does not exist in MinIO: {e}"
                )
                return None
            raise

    def _upload_to_minio(self, key: str, data_bytes: bytes, content_type: str = "image/jpeg"):
        self._get_s3_client().put_object(
            Bucket=worker_settings.minio_bucket,
            Key=key,
            Body=data_bytes,
            ContentType=content_type,
        )

    def _extract_image_metadata_and_thumbnail(
        self, image_bytes: bytes, file_id: str
    ) -> tuple[Dict[str, Any], Optional[str]]:
        """Extract image dimensions, EXIF, color mode, and upload a 300x300 JPEG thumbnail."""
        img = PILImage.open(io.BytesIO(image_bytes))
        width, height = img.size
        img_format = img.format or "JPEG"
        color_mode = img.mode

        exif_data: Dict[str, Any] = {}
        try:
            raw_exif = img.getexif() if hasattr(img, "getexif") else getattr(img, "_getexif", lambda: None)()
            if raw_exif:
                for tag_id, value in raw_exif.items():
                    tag_name = str(ExifTags.TAGS.get(tag_id, tag_id))
                    if isinstance(value, (str, int, float, bool)):
                        exif_data[tag_name] = value
                    else:
                        exif_data[tag_name] = str(value)[:200]
        except Exception as e:
            logger.debug(f"EXIF extraction skipped for {file_id}: {e}")

        thumb_key: Optional[str] = None
        try:
            thumb_img = img.convert("RGB")
            thumb_img.thumbnail(THUMBNAIL_SIZE, PILImage.Resampling.LANCZOS)
            buf = io.BytesIO()
            thumb_img.save(buf, format="JPEG", quality=85)
            thumb_key = f"thumbnails/{file_id}.jpg"
            self._upload_to_minio(thumb_key, buf.getvalue(), content_type="image/jpeg")
        except Exception as e:
            logger.warning(f"Thumbnail generation failed for {file_id}: {e}")

        return {
            "width": width,
            "height": height,
            "format": img_format,
            "color_mode": color_mode,
            "exif": exif_data,
        }, thumb_key

    def _resolve_llm(self, llm_config: Optional[dict], file_id: Optional[str]):
        """Always connect to DB to fetch file owner's live LLM config."""
        if file_id:
            live_llm = self._get_user_llm_for_file(file_id)
            if live_llm is not None:
                return live_llm
        if llm_config and llm_config.get("provider") and llm_config.get("model"):
            try:
                from llm_utils_llm import LLMFactory

                return LLMFactory.create_llm(llm_config)
            except Exception as e:
                logger.warning(f"Could not initialize LLM from task message llm_config: {e}")
        return None

    def _get_user_llm_for_file(self, file_id: str):
        """Fetch the LLM configured by the owner of this file (LangChain ecosystem)."""
        try:
            from app.database import SessionLocal
            from app.models import StorageFile
            from app.services.llm_provider_service import get_user_llm_config
            from llm_utils_llm import LLMFactory

            with SessionLocal() as db:
                f = db.query(StorageFile).filter(StorageFile.id == file_id).first()
                if not f or not f.user_id:
                    return None
                cfg = get_user_llm_config(str(f.user_id))
                if not cfg or not cfg.get("provider") or not cfg.get("model"):
                    return None
                llm_cfg = {
                    "provider": cfg["provider"],
                    "model": cfg["model"],
                    "api_key": cfg.get("api_key"),
                    "host": cfg.get("host"),
                    "temperature": 0.0,
                }
                return LLMFactory.create_llm(llm_cfg)
        except Exception as e:
            logger.debug(f"Could not load user LLM for file {file_id}: {e}")
            return None

    def _generate_vision_caption_and_tags(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        file_id: Optional[str] = None,
        llm_config: Optional[dict] = None,
    ) -> tuple[str, List[str]]:
        """Use the owner's configured Vision LLM to generate a detailed caption and semantic tags."""
        if not worker_settings.image_auto_caption:
            return "", []
        try:
            user_llm = self._resolve_llm(llm_config, file_id)
            if not user_llm:
                logger.info(f"Vision auto-captioning skipped for '{filename}': owner has not configured LLM.")
                return "", []

            from langchain_core.messages import HumanMessage
            b64_img = base64.b64encode(image_bytes).decode("utf-8")
            media_type = mime_type if mime_type.startswith("image/") else "image/jpeg"

            from app.prompts import load_prompt

            prompt = load_prompt("vision_caption.md")
            msg = HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{media_type};base64,{b64_img}"},
                    },
                ]
            )
            resp = user_llm.invoke([msg])
            content = resp.content
            if isinstance(content, list):
                parts = []
                for block in content:
                    if isinstance(block, str):
                        parts.append(block)
                    elif isinstance(block, dict) and block.get("type") == "text":
                        parts.append(str(block.get("text", "")))
                raw_text = "\n".join(parts).strip()
            else:
                raw_text = (content if isinstance(content, str) else str(content)).strip()

            caption = raw_text
            tags: List[str] = []
            if "TAGS:" in raw_text:
                parts = raw_text.rsplit("TAGS:", 1)
                caption = parts[0].strip()
                tags = [t.strip().lower() for t in parts[1].split(",") if t.strip()]
            return caption, tags
        except Exception as e:
            logger.warning(f"Vision auto-captioning skipped for '{filename}': {e}")
            return "", []

    def _extract_image_ocr(self, image_bytes: bytes, filename: str) -> str:
        """Run OCR on the image to extract embedded text (receipts, screenshots, diagrams)."""
        if not worker_settings.image_auto_ocr:
            return ""
        try:
            from llm_utils_parser import extract_text

            services = self._get_services()
            ocr_text = extract_text(filename, image_bytes, config=services.rag_config)
            return (ocr_text or "").strip()
        except Exception as e:
            logger.warning(f"Image OCR extraction skipped for '{filename}': {e}")
            return ""

    def _store_clip_embedding(
        self,
        image_bytes: bytes,
        filename: str,
        file_id: str,
        minio_key: str,
        thumb_key: Optional[str],
        width: int,
        height: int,
        mime_type: str,
        caption: str,
        tags: List[str],
    ) -> bool:
        """Encode image with CLIP ViT-L-14 and store vector in PGVector 'images' collection."""
        try:
            from app.services.clip_client import embed_image_bytes
            from app.database import SessionLocal
            from sqlalchemy import text

            embedding = embed_image_bytes(
                image_bytes,
                filename=filename,
                base_url=worker_settings.clip_service_url,
            )

            db = SessionLocal()
            try:
                # Ensure 'images' collection exists in langchain_pg_collection
                row = db.execute(
                    text("SELECT uuid FROM langchain_pg_collection WHERE name = :name"),
                    {"name": CLIP_COLLECTION},
                ).fetchone()
                if row:
                    collection_id = row[0]
                else:
                    collection_id = str(uuid.uuid4())
                    db.execute(
                        text(
                            """
                            INSERT INTO langchain_pg_collection (uuid, name, cmetadata)
                            VALUES (:uuid, :name, :meta)
                            """
                        ),
                        {
                            "uuid": collection_id,
                            "name": CLIP_COLLECTION,
                            "meta": json.dumps({"model": "ViT-L-14", "dimensions": len(embedding)}),
                        },
                    )

                # Remove any prior vector for this file_id before inserting
                db.execute(
                    text(
                        """
                        DELETE FROM langchain_pg_embedding
                        WHERE collection_id = :cid
                          AND cmetadata::jsonb ->> 'file_id' = :file_id
                        """
                    ),
                    {"cid": collection_id, "file_id": file_id},
                )

                cmetadata = {
                    "file_id": file_id,
                    "image_id": file_id,
                    "unique_filename": file_id,
                    "filename": filename,
                    "minio_key": minio_key,
                    "thumbnail_key": thumb_key,
                    "width": width,
                    "height": height,
                    "mime_type": mime_type,
                    "caption": caption,
                    "tags": tags,
                }
                db.execute(
                    text(
                        """
                        INSERT INTO langchain_pg_embedding (id, collection_id, embedding, document, cmetadata)
                        VALUES (:id, :cid, CAST(:emb AS vector), :doc, CAST(:meta AS json))
                        """
                    ),
                    {
                        "id": str(uuid.uuid4()),
                        "cid": collection_id,
                        "emb": str(embedding),
                        "doc": caption or filename,
                        "meta": json.dumps(cmetadata),
                    },
                )
                db.commit()
                logger.info(f"Stored CLIP ViT-L-14 vector for image {file_id} ('{filename}').")
                return True
            finally:
                db.close()
        except Exception as e:
            logger.warning(f"CLIP vector indexing skipped/failed for image {file_id}: {e}")
            return False

    def _execute_image_pipeline(
        self,
        file_id: str,
        minio_key: str,
        filename: str,
        mime_type: str,
        file_bytes: bytes,
        llm_config: Optional[dict] = None,
    ) -> dict:
        """Full multimodal extraction & indexing pipeline for an uploaded image."""
        self.check_cancellation(file_id)

        meta_info, thumb_key = self._extract_image_metadata_and_thumbnail(file_bytes, file_id)
        width = meta_info["width"]
        height = meta_info["height"]

        self.check_cancellation(file_id)

        # Fast-path: ensure CLIP vector is stored immediately in PGVector
        clip_indexed = self._store_clip_embedding(
            image_bytes=file_bytes,
            filename=filename,
            file_id=file_id,
            minio_key=minio_key,
            thumb_key=thumb_key,
            width=width,
            height=height,
            mime_type=mime_type,
            caption="",
            tags=[],
        )

        self.check_cancellation(file_id)

        caption, tags = self._generate_vision_caption_and_tags(
            file_bytes, mime_type, filename, file_id=file_id, llm_config=llm_config
        )

        self.check_cancellation(file_id)

        ocr_text = self._extract_image_ocr(file_bytes, filename)

        self.check_cancellation(file_id)

        # Update CLIP vector record with rich caption and tags
        if caption or tags:
            self._store_clip_embedding(
                image_bytes=file_bytes,
                filename=filename,
                file_id=file_id,
                minio_key=minio_key,
                thumb_key=thumb_key,
                width=width,
                height=height,
                mime_type=mime_type,
                caption=caption,
                tags=tags,
            )

        self.check_cancellation(file_id)

        # Dual-index caption + OCR text into the 'documents' RAG collection so text search also finds this image
        doc_parts = [f"[Image File: {filename} | File ID: {file_id} | Dimensions: {width}x{height}]"]
        if caption:
            doc_parts.append(f"[Visual Description / Caption]\n{caption}")
        if tags:
            doc_parts.append(f"[Visual Tags]: {', '.join(tags)}")
        if ocr_text:
            doc_parts.append(f"[Extracted Text (OCR)]\n{ocr_text}")

        combined_text = "\n\n".join(doc_parts)
        chunk_count = 1
        try:
            services = self._get_services()
            res = services.indexing_service.index_sync(
                {
                    "action": "index",
                    "text_content": combined_text,
                    "filename": filename,
                    "file_id": file_id,
                    "collection_name": "documents",
                    "metadata": {
                        "file_id": file_id,
                        "filename": filename,
                        "file_type": "image",
                        "width": width,
                        "height": height,
                    },
                    "check_cancellation": lambda: self.check_cancellation(file_id),
                }
            )
            if res.get("status") == "success":
                chunk_count = max(1, int(res.get("indexed_documents", 1)))
        except TaskCancelledException:
            raise
        except Exception as e:
            logger.warning(f"Text dual-indexing for image {file_id} failed: {e}")

        self.check_cancellation(file_id)

        return {
            "status": "indexed",
            "chunk_count": chunk_count,
            "extras": {
                "width": width,
                "height": height,
                "format": meta_info["format"],
                "color_mode": meta_info["color_mode"],
                "exif": meta_info["exif"],
                "thumbnail_key": thumb_key,
                "caption": caption,
                "ocr_text": ocr_text,
                "tags": tags,
                "clip_indexed": clip_indexed,
                "content_preview": combined_text[:600],
            },
        }

    def execute(self, data: dict) -> dict:
        doc_id = str(data["doc_id"])
        minio_key = data["minio_key"]
        filename = data["filename"]
        file_type = data.get("file_type") or "document"
        mime_type = data.get("mime_type") or "application/octet-stream"

        llm_config = data.get("llm_config")
        parsing_strategy = data.get("parsing_strategy")

        logger.info(
            f"Indexing file {doc_id} ('{filename}', type='{file_type}', "
            f"strategy={parsing_strategy or 'auto'})..."
        )

        # Pre-check: if document was deleted, cancelled, or already indexed in DB, skip indexing
        self.check_cancellation(doc_id)
        status = self._get_file_db_status(doc_id)
        if status in ("deleting", "deleted"):
            logger.info(
                f"File {doc_id} ('{filename}') was deleted or marked for deletion prior to indexing. Skipping."
            )
            return {"status": "skipped", "reason": "file_deleted_or_cancelled"}
        if status == "indexed":
            logger.info(
                f"File {doc_id} ('{filename}') is already indexed in DB. Skipping redundant run."
            )
            return {"status": "skipped", "reason": "already_indexed"}

        # 1. Fetch raw file bytes from MinIO
        file_bytes = self._get_file_from_minio(minio_key)
        if file_bytes is None:
            logger.info(
                f"File {doc_id} ('{filename}') object '{minio_key}' not found in MinIO. Skipping indexing."
            )
            return {"status": "skipped", "reason": "minio_key_not_found"}

        self.check_cancellation(doc_id)

        # Pre-cleanup: Delete any existing vector embeddings for this file_id across collections
        # to ensure re-indexing or retry tasks never create duplicate chunks.
        services = self._get_services()
        for coll in ("documents", "images"):
            try:
                services.deletion_service.delete_sync(
                    {
                        "action": "delete",
                        "collection_name": coll,
                        "file_id": doc_id,
                        "unique_filename": doc_id,
                    }
                )
            except Exception as cleanup_err:
                logger.debug(f"Pre-indexing vector cleanup on collection '{coll}' for {doc_id}: {cleanup_err}")

        # 2. Route images through the multimodal CLIP + Vision + OCR pipeline
        if file_type == "image":
            return self._execute_image_pipeline(
                file_id=doc_id,
                minio_key=minio_key,
                filename=filename,
                mime_type=mime_type,
                file_bytes=file_bytes,
                llm_config=llm_config,
            )

        # 3. Route PDF documents with user's configured LLM through VLM Parser + Hierarchical Chunking
        is_pdf = filename.lower().endswith(".pdf") or mime_type == "application/pdf"
        if is_pdf:
            user_llm = self._resolve_llm(llm_config, doc_id)
            if user_llm is not None:
                try:
                    self.check_cancellation(doc_id)
                    logger.info(
                        f"PDF {doc_id} ('{filename}'): parsing with user's VLM and hierarchical ParentChild chunking..."
                    )
                    from llm_utils_parser.vlm_pdf_extractor import VLMPDFExtractor

                    vlm_extractor = VLMPDFExtractor(
                        llm=user_llm,
                        timeout=worker_settings.vlm_timeout,
                        max_concurrency=worker_settings.vlm_max_concurrency,
                    )
                    extracted_text, vlm_meta = vlm_extractor.extract_bytes(
                        file_bytes,
                        filename=filename,
                        check_cancellation=lambda: self.check_cancellation(doc_id),
                    )

                    self.check_cancellation(doc_id)

                    services = self._get_services()
                    res = services.indexing_service.index_sync(
                        {
                            "action": "index",
                            "text_content": extracted_text,
                            "filename": filename,
                            "file_id": doc_id,
                            "collection_name": "documents",
                            # Per-data-type profile (token-sized, structure-aware, page locators)
                            "chunking_config": {"provider": "profile", "file_type": "document"},
                            "extraction_metadata": {
                                **vlm_meta,
                                "file_type": "document",
                                "file_id": doc_id,
                                "parsing_strategy": "vlm_hierarchical",
                            },
                            "check_cancellation": lambda: self.check_cancellation(doc_id),
                        }
                    )

                    if res.get("status") == "error":
                        raise RuntimeError(res.get("error", "Unknown indexing error"))

                    self.check_cancellation(doc_id)

                    chunk_count = res.get("indexed_documents", 0)
                    chunking_meta = res.get("chunking_metadata", {})
                    logger.info(
                        f"PDF {doc_id} ('{filename}') indexed successfully with VLM + ParentChild. "
                        f"Chunks: {chunk_count}"
                    )
                    return {
                        "status": "indexed",
                        "chunk_count": chunk_count,
                        "extras": {
                            **vlm_meta,
                            "content_preview": extracted_text[:2500],
                            "extracted_text": extracted_text[:80000],
                            "ocr_text": extracted_text[:20000],
                            "chunking": {
                                **_summarize_chunking(res.get("chunking_config")),
                                "child_chunks": chunk_count,
                                **chunking_meta,
                            },
                        },
                    }
                except TaskCancelledException:
                    raise
                except Exception as vlm_err:
                    logger.error(
                        f"VLM indexing pipeline failed for PDF {doc_id} ('{filename}'): {vlm_err}. "
                        "Strict No-Fallback policy: returning failed status with error message."
                    )
                    return {
                        "status": "failed",
                        "error": f"Lỗi khi xử lý tài liệu bằng mô hình đã chọn: {vlm_err}",
                        "extras": {
                            "file_id": doc_id,
                            "filename": filename,
                            "file_type": "document",
                            "last_error": str(vlm_err),
                        },
                    }

        # 4. Route documents, code, spreadsheets, and presentations through default RAG IndexingService
        self.check_cancellation(doc_id)

        file_stream = io.BytesIO(file_bytes)
        file_stream.name = filename

        services = self._get_services()
        res = services.indexing_service.index_sync(
            {
                "action": "index",
                "context": file_stream,
                "filename": filename,
                "file_id": doc_id,
                "collection_name": "documents",
                # Per-data-type profile: code → symbol-aware, spreadsheet → row/sheet-aware,
                # presentation → slide-aware, documents → heading-aware; sized in tokens.
                "chunking_config": {"provider": "profile", "file_type": file_type},
                "check_cancellation": lambda: self.check_cancellation(doc_id),
            }
        )

        if res.get("status") == "error":
            raise RuntimeError(res.get("error", "Unknown indexing error"))

        self.check_cancellation(doc_id)

        chunk_count = res.get("indexed_documents", 0)
        extraction_meta = dict(res.get("extraction_metadata", {}) or {})
        chunking_meta = res.get("chunking_metadata", {})
        if extraction_meta.get("ocr_used") and extraction_meta.get("extracted_text"):
            extraction_meta.setdefault("ocr_text", extraction_meta["extracted_text"][:20000])

        logger.info(
            f"File {doc_id} ('{filename}', type='{file_type}') indexed. "
            f"Chunks: {chunk_count}"
        )

        return {
            "status": "indexed",
            "chunk_count": chunk_count,
            "extras": {
                **extraction_meta,
                "chunking": {
                    **_summarize_chunking(res.get("chunking_config")),
                    "child_chunks": chunk_count,
                    **chunking_meta,
                },
            },
        }


def _summarize_chunking(chunking_config: Optional[dict]) -> dict:
    """Flatten the resolved chunking config for the file's extracted_metadata."""
    cfg = chunking_config or {}
    provider = cfg.get("provider", "parent_child")
    params = cfg.get(provider, {}) if isinstance(cfg.get(provider), dict) else {}
    keys = (
        "content_kind",
        "language",
        "length_unit",
        "tokenizer",
        "parent_chunk_size",
        "parent_chunk_overlap",
        "child_chunk_size",
        "child_chunk_overlap",
    )
    return {"provider": provider, **{k: params[k] for k in keys if params.get(k) is not None}}


def main():
    logger.info("=== Unified File & Image Index Worker Starting ===")
    logger.info(f"MQ Type: {worker_settings.mq_type}")
    logger.info(f"Broker: {worker_settings.mq_broker_url}")
    logger.info(f"Topic: {worker_settings.mq_index_topic}")
    logger.info(f"Group: {worker_settings.mq_consumer_group}")

    os.environ.setdefault("MQ_BROKER_URL", worker_settings.mq_broker_url)
    os.environ.setdefault("GROUP_ID", worker_settings.mq_consumer_group)

    consumer = create_consumer(
        mq_type=worker_settings.mq_type,
        mq_broker_url=worker_settings.mq_broker_url,
        queue_name=worker_settings.mq_index_topic,
        max_poll_interval_ms=worker_settings.kafka_max_poll_interval_ms,
        max_poll_records=worker_settings.kafka_max_poll_records,
        session_timeout_ms=worker_settings.kafka_session_timeout_ms,
    )

    worker = IndexWorker(consumer)

    def shutdown(signum, frame):
        logger.info("Shutdown signal received, stopping worker...")
        consumer.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    logger.info("Index worker is now consuming messages...")
    worker.start()


if __name__ == "__main__":
    main()
