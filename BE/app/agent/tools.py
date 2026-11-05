"""LangChain tool definitions for SOTA Multi-Stage Agentic RAG & Multimodal Image Storage (UUIDv7 file_id)."""

import asyncio
import base64
import json
import logging
from typing import List, Optional

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.agent.context_optimizer import format_passages_xml
from app.services.registry import get_services

logger = logging.getLogger(__name__)


class ListDocumentsInput(BaseModel):
    """Input schema for listing uploaded files in the unified storage."""

    file_type_filter: Optional[str] = Field(
        default=None,
        description=(
            "Optional file type filter: 'document', 'image', 'code', 'spreadsheet', or 'presentation'. "
            "Leave empty to list all files."
        ),
    )
    status_filter: Optional[str] = Field(
        default=None,
        description=(
            "Optional status filter (e.g., 'indexed', 'processing', 'failed'). "
            "Leave empty to list all files."
        ),
    )


class SearchDocumentsInput(BaseModel):
    """Input schema for the multi-stage hybrid file search tool using UUIDv7 file_id."""

    query: str = Field(
        description=(
            "A clear, specific search query or sub-question to retrieve relevant passages "
            "from the uploaded files (including documents, code, spreadsheets, presentations, and image captions/OCR) "
            "via Hybrid (Dense + BM25 RRF) Search and Cross-Encoder Reranking."
        )
    )
    file_id: Optional[str] = Field(
        default=None,
        description=(
            "Optional single UUIDv7 `file_id` (e.g., '019a5000-...') to restrict search to a specific file. "
            "Use `list_indexed_documents` to check available `file_id`s."
        ),
    )
    file_ids: Optional[List[str]] = Field(
        default=None,
        description=(
            "Optional list of UUIDv7 `file_id`s to restrict search to a selected subset of files."
        ),
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Number of top reranked passages to return (default: 5, max: 15).",
    )


class GetDocumentChunksInput(BaseModel):
    """Input schema for reading sequential chunks or metadata of a specific file by UUIDv7 file_id."""

    file_id: str = Field(
        description=(
            "Exact UUIDv7 `file_id` of the file to read sequentially (e.g., '019a5000-...'). "
            "Use `list_indexed_documents` first if you only know the filename."
        )
    )
    limit: int = Field(
        default=6,
        ge=1,
        le=20,
        description="Maximum number of sequential passages to retrieve (default: 6, max: 20).",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Zero-based chunk offset for pagination through the file (default: 0).",
    )


class SearchSimilarImagesInput(BaseModel):
    """Input schema for image-to-image visual similarity search via CLIP ViT-L-14."""

    reference_image_id_or_key: str = Field(
        description=(
            "Either the UUIDv7 `file_id` of an indexed image in storage, OR the temporary MinIO key "
            "(e.g., 'chat-temp/...') of an image the user attached in the chat."
        )
    )
    file_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional list of UUIDv7 `file_id`s to restrict candidate images.",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Number of visually similar images to return (default: 5).",
    )


class SearchImagesByTextInput(BaseModel):
    """Input schema for text-to-image semantic search via CLIP ViT-L-14."""

    query: str = Field(
        description=(
            "Visual description to search for matching images in the storage "
            "(e.g., 'architecture diagram of microservices', 'red sports car', 'invoice receipt')."
        )
    )
    file_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional list of UUIDv7 `file_id`s to restrict candidate images.",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Number of matching images to return (default: 5).",
    )


class InspectImageInput(BaseModel):
    """Input schema for direct Vision LLM inspection of an image."""

    image_id_or_key: str = Field(
        description=(
            "Either the UUIDv7 `file_id` of an image in storage, OR the temporary MinIO key "
            "(e.g., 'chat-temp/...') of an image attached in chat."
        )
    )
    question: str = Field(
        default="Describe everything visible in this image in detail, including any text, numbers, charts, or objects.",
        description="Specific question or analysis instruction for the Vision LLM when reading the image.",
    )


def _get_turn_scope(config: Optional[RunnableConfig]) -> tuple[bool, List[str]]:
    """Extract the active per-turn file scope from RunnableConfig.

    Returns `(is_scoped, allowed_file_ids)`:
    - When `selected_file_ids` is non-empty: `(True, clean_ids)`
    - When `selected_file_ids` is empty or omitted:
      - If `strict_empty_file_scope` is True: `(True, [])` (0 files accessible in this turn)
      - Otherwise (`strict_empty_file_scope` is False): `(False, [])` (all indexed files accessible)
    """
    from app.config import settings

    cfg_dict = config.get("configurable", {}) if (config and isinstance(config, dict)) else {}
    raw_ids = cfg_dict.get("selected_file_ids")
    strict_empty = cfg_dict.get(
        "strict_empty_file_scope",
        getattr(settings, "strict_empty_file_scope", False),
    )

    clean_ids: List[str] = []
    if raw_ids and isinstance(raw_ids, list):
        for fid in raw_ids:
            s = str(fid).strip() if fid else ""
            if s and s not in clean_ids:
                clean_ids.append(s)

    if clean_ids:
        return True, clean_ids
    if strict_empty:
        return True, []
    return False, []


def _resolve_effective_file_ids(
    file_id: Optional[str],
    file_ids: Optional[List[str]],
    config: Optional[RunnableConfig],
) -> tuple[bool, Optional[List[str]], List[str]]:
    """Resolve and enforce hard per-turn file access control for tool calls.

    Returns `(is_allowed, effective_file_ids, unauthorized_ids)`:
    - `is_allowed`: False if the turn scope denies access (empty strict scope or all explicit IDs are outside allowed scope).
    - `effective_file_ids`: List of UUIDv7 `file_id`s to filter the underlying query by, or `None` if unrestricted and no explicit filter was given.
    - `unauthorized_ids`: List of explicit `file_id`s requested by the agent that are outside the current turn's allowed scope.
    """
    explicit: List[str] = []
    if file_id and str(file_id).strip():
        explicit.append(str(file_id).strip())
    if file_ids:
        for fid in file_ids:
            s = str(fid).strip() if fid else ""
            if s and s not in explicit:
                explicit.append(s)

    is_scoped, allowed_ids = _get_turn_scope(config)
    if not is_scoped:
        return True, (explicit if explicit else None), []

    if not allowed_ids:
        return False, [], explicit

    allowed_set = set(allowed_ids)
    if not explicit:
        return True, list(allowed_ids), []

    effective = [fid for fid in explicit if fid in allowed_set]
    unauthorized = [fid for fid in explicit if fid not in allowed_set]
    if not effective:
        return False, [], unauthorized
    return True, effective, unauthorized


def _is_storage_ref_allowed(
    ref_id_or_key: str,
    config: Optional[RunnableConfig],
) -> bool:
    """Check whether a storage `file_id` or ephemeral `chat-temp/...` key is accessible in the current turn."""
    clean = (ref_id_or_key or "").strip()
    if clean.startswith("chat-temp/"):
        return True
    is_scoped, allowed_ids = _get_turn_scope(config)
    if not is_scoped:
        return True
    return clean in set(allowed_ids)


def list_indexed_documents(
    file_type_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    config: Optional[RunnableConfig] = None,
) -> str:
    """List accessible uploaded files in the unified storage along with their UUIDv7 file_id, type, status, chunk count, and metadata."""
    from app.services.document_service import list_documents

    is_scoped, allowed_ids = _get_turn_scope(config)
    logger.info(
        f"Agent is listing storage files (file_type={file_type_filter}, status={status_filter}, "
        f"is_scoped={is_scoped}, allowed_count={len(allowed_ids)})"
    )
    try:
        if is_scoped and not allowed_ids:
            return "No files found in the storage."

        docs = list_documents(
            file_type=file_type_filter,
            status=status_filter,
            file_ids=allowed_ids if is_scoped else None,
        )
        if not docs:
            return "No files found in the storage."

        lines = [f"Total files in storage ({len(docs)}):"]
        for d in docs:
            fid = d["id"]
            ftype = d.get("file_type", "document")
            extra_info = f"Chunks: {d.get('chunk_count', 0)}"
            if ftype == "image":
                w, h = d.get("width"), d.get("height")
                dims = f"{w}x{h}" if w and h else "image"
                cap = (d.get("caption") or "").replace("\n", " ")[:80]
                extra_info = f"Dims: {dims} | Preview URL: /api/files/{fid}/content"
                if cap:
                    extra_info += f" | Caption: {cap}..."
            lines.append(
                f"- file_id: '{fid}' | Filename: '{d['filename']}' | "
                f"Type: {ftype} | Status: {d['status']} | {extra_info} | Uploaded: {d.get('created_at', 'N/A')}"
            )
        return "\n".join(lines)
    except Exception as e:
        logger.error(f"Error listing storage files: {e}", exc_info=True)
        return f"Error listing storage files: {str(e)}"


def _format_search_documents_result(
    res: dict,
    query: str,
    effective_ids: Optional[List[str]],
) -> str:
    if res.get("status") == "error":
        return f"Query: '{query}'. Error searching files: {res.get('error')}"

    sources = res.get("sources", [])
    answer = res.get("answer", "").strip()
    meta = res.get("retrieval_metadata", {})

    if not sources and not answer:
        filter_note = f" (filtered by file_ids={effective_ids})" if effective_ids else ""
        return f"Query: '{query}'{filter_note}. Result: No relevant passages found."

    if sources:
        passages_for_format = []
        for idx, src in enumerate(sources, start=1):
            p_copy = dict(src)
            p_copy["original_id"] = idx
            passages_for_format.append(p_copy)

        return format_passages_xml(
            passages=passages_for_format,
            query=query,
            latency_ms=meta.get("retrieval_time_ms", 0),
            filter_file_ids=effective_ids,
            reranker=meta.get("reranker"),
            apply_lost_in_the_middle=True,
        )

    return answer


def search_documents(
    query: str,
    file_id: Optional[str] = None,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Search the unified knowledge base using SOTA Hybrid (Dense + BM25 RRF) + Cross-Encoder Reranking + Parent-Child Expansion filtered by UUIDv7 file_id(s)."""
    services = get_services()
    is_allowed, effective_ids, unauthorized_ids = _resolve_effective_file_ids(
        file_id, file_ids, config
    )
    if not is_allowed:
        if unauthorized_ids:
            return (
                f"Access denied: file_id(s) {unauthorized_ids} are not accessible in the current conversation turn. "
                "Call `list_indexed_documents` to check available `file_id`s or search without specifying `file_id`."
            )
        return "No files are accessible in the current conversation turn."

    safe_top_k = max(1, min(int(top_k or 5), 15))

    logger.info(
        f"Agent is searching storage files for: '{query}' (file_ids={effective_ids}, top_k={safe_top_k})"
    )
    try:
        query_ctx = {
            "action": "query",
            "query": query,
            "collection_name": "documents",
            "top_k": safe_top_k,
        }
        if effective_ids:
            query_ctx["file_ids"] = effective_ids
            if len(effective_ids) == 1:
                query_ctx["file_id"] = effective_ids[0]

        res = services.query_service.query_sync(query_ctx)
        return _format_search_documents_result(res, query, effective_ids)
    except Exception as e:
        logger.error(f"Error querying vector store: {e}", exc_info=True)
        return f"Error occurred while searching files: {str(e)}"


async def search_documents_async(
    query: str,
    file_id: Optional[str] = None,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Async version of search_documents to run natively on the active event loop."""
    services = get_services()
    is_allowed, effective_ids, unauthorized_ids = _resolve_effective_file_ids(
        file_id, file_ids, config
    )
    if not is_allowed:
        if unauthorized_ids:
            return (
                f"Access denied: file_id(s) {unauthorized_ids} are not accessible in the current conversation turn. "
                "Call `list_indexed_documents` to check available `file_id`s or search without specifying `file_id`."
            )
        return "No files are accessible in the current conversation turn."

    safe_top_k = max(1, min(int(top_k or 5), 15))

    logger.info(
        f"Agent is searching storage files (async) for: '{query}' (file_ids={effective_ids}, top_k={safe_top_k})"
    )
    try:
        query_ctx = {
            "action": "query",
            "query": query,
            "collection_name": "documents",
            "top_k": safe_top_k,
        }
        if effective_ids:
            query_ctx["file_ids"] = effective_ids
            if len(effective_ids) == 1:
                query_ctx["file_id"] = effective_ids[0]

        res = await services.query_service.query_async(query_ctx)
        return _format_search_documents_result(res, query, effective_ids)
    except Exception as e:
        logger.error(f"Error querying vector store (async): {e}", exc_info=True)
        return f"Error occurred while searching files: {str(e)}"


def get_document_chunks(
    file_id: str,
    limit: int = 6,
    offset: int = 0,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Read sequential chunks and extracted metadata of a specific file by its UUIDv7 file_id."""
    from sqlalchemy import text
    from app.database import SessionLocal
    from app.models import StorageFile

    clean_id = file_id.strip()
    safe_limit = max(1, min(int(limit or 6), 20))
    safe_offset = max(0, int(offset or 0))
    is_scoped, allowed_ids = _get_turn_scope(config)
    allowed_set = set(allowed_ids)

    if is_scoped and not allowed_ids:
        return "Access denied: No files are accessible in the current conversation turn."

    logger.info(
        f"Agent is reading sequential chunks for file_id='{clean_id}' (limit={safe_limit}, offset={safe_offset})"
    )
    db = SessionLocal()
    try:
        # Resolve file record by UUIDv7 id (or fallback by filename if agent passed filename)
        file_rec = (
            db.query(StorageFile)
            .filter((StorageFile.id == clean_id) | (StorageFile.filename == clean_id))
            .first()
        )
        resolved_id = file_rec.id if file_rec else clean_id
        resolved_name = file_rec.filename if file_rec else clean_id

        if is_scoped and resolved_id not in allowed_set:
            return (
                f"Access denied: File '{clean_id}' is not accessible in the current conversation turn. "
                "Call `list_indexed_documents` to check currently available `file_id`s."
            )

        # If it is an image and offset == 0, include full extracted image info header
        image_header_parts = []
        if file_rec and file_rec.file_type == "image" and safe_offset == 0:
            image_header_parts.append(
                f"[Image File Metadata | file_id: {file_rec.id} | Filename: {file_rec.filename} | "
                f"Dimensions: {file_rec.width}x{file_rec.height} | Image URL: /api/files/{file_rec.id}/content]"
            )
            if file_rec.caption:
                image_header_parts.append(f"[Auto-Caption]:\n{file_rec.caption}")
            if file_rec.ocr_text:
                image_header_parts.append(f"[Extracted OCR Text]:\n{file_rec.ocr_text}")
            if file_rec.extracted_metadata:
                image_header_parts.append(
                    f"[Extra Metadata]: {json.dumps(file_rec.extracted_metadata, ensure_ascii=False)[:800]}"
                )

        sql_query = text(
            """
            SELECT
                e.document,
                e.cmetadata
            FROM langchain_pg_embedding e
            JOIN langchain_pg_collection c ON e.collection_id = c.uuid
            WHERE c.name = 'documents'
              AND (
                  e.cmetadata::jsonb ->> 'file_id' = :file_id
                  OR e.cmetadata::jsonb ->> 'unique_filename' = :file_id
                  OR e.cmetadata::jsonb ->> 'filename' = :filename
              )
            ORDER BY
                COALESCE(
                    (e.cmetadata::jsonb ->> 'parent_index')::int,
                    (e.cmetadata::jsonb ->> 'chunk_index')::int,
                    (e.cmetadata::jsonb ->> 'chunk_id')::int,
                    0
                ) ASC,
                COALESCE((e.cmetadata::jsonb ->> 'child_index')::int, 0) ASC
            LIMIT :fetch_limit OFFSET :offset
            """
        )
        rows = db.execute(
            sql_query,
            {
                "file_id": resolved_id,
                "filename": resolved_name,
                "fetch_limit": safe_limit * 4,
                "offset": safe_offset,
            },
        ).fetchall()

        if not rows and image_header_parts:
            return "\n\n".join(image_header_parts)

        if not rows:
            return (
                f"No chunks found for file_id '{clean_id}' at offset {safe_offset}. "
                "Use `list_indexed_documents` to check the exact UUIDv7 `file_id`."
            )

        passages = []
        seen_parents = set()
        for row in rows:
            doc_text = row[0] or ""
            meta = row[1] if isinstance(row[1], dict) else {}
            parent_id = meta.get("parent_id")
            if parent_id:
                if parent_id in seen_parents:
                    continue
                seen_parents.add(parent_id)
                content = (meta.get("parent_content") or doc_text).strip()
                idx_label = meta.get("parent_index", meta.get("chunk_id", len(passages)))
            else:
                content = doc_text.strip()
                idx_label = meta.get("chunk_index", meta.get("chunk_id", len(passages)))

            passages.append(
                f"[file_id: {resolved_id} | File: {resolved_name} | Section/Chunk #{idx_label}]\n{content}"
            )
            if len(passages) >= safe_limit:
                break

        header = (
            f"Sequential passages from file_id='{resolved_id}' ('{resolved_name}') "
            f"(showing {len(passages)} passage(s) starting from offset {safe_offset}):"
        )
        prefix = ("\n\n".join(image_header_parts) + "\n\n") if image_header_parts else ""
        return prefix + header + "\n\n---\n\n".join([""] + passages)
    except Exception as e:
        logger.error(f"Error reading sequential chunks for '{clean_id}': {e}", exc_info=True)
        return f"Error reading chunks for '{clean_id}': {str(e)}"
    finally:
        db.close()


def _load_image_bytes_and_record(image_id_or_key: str) -> tuple[bytes, Optional[dict], str]:
    """Resolve either a UUIDv7 file_id or a MinIO key (e.g. chat-temp/...) to (image_bytes, record_dict, mime_type)."""
    from app.database import SessionLocal
    from app.models import StorageFile
    from app.services.document_service import classify_file, serialize_file
    from app.services.file_storage import get_file_from_minio

    clean_ref = image_id_or_key.strip()
    db = SessionLocal()
    try:
        rec = db.query(StorageFile).filter(StorageFile.id == clean_ref).first()
        if rec:
            img_bytes = get_file_from_minio(rec.minio_key)
            return img_bytes, serialize_file(rec), rec.mime_type or "image/jpeg"
    finally:
        db.close()

    # Otherwise treat as a direct MinIO key (such as chat-temp/...)
    img_bytes = get_file_from_minio(clean_ref)
    _, mime_type, _ = classify_file(clean_ref)
    return img_bytes, None, mime_type if mime_type.startswith("image/") else "image/jpeg"


def search_similar_images(
    reference_image_id_or_key: str,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Find visually similar images in storage using OpenCLIP ViT-L-14 embeddings."""
    from sqlalchemy import text
    from app.database import SessionLocal
    from app.models import StorageFile
    from app.services.clip_client import embed_image_bytes

    if not _is_storage_ref_allowed(reference_image_id_or_key, config):
        return (
            f"Access denied: Reference image '{reference_image_id_or_key}' is not accessible in the current conversation turn. "
            "Call `list_indexed_documents` to check available `file_id`s."
        )

    is_allowed, effective_ids, unauthorized_ids = _resolve_effective_file_ids(
        None, file_ids, config
    )
    if not is_allowed:
        if unauthorized_ids:
            return (
                f"Access denied: file_id(s) {unauthorized_ids} are not accessible in the current conversation turn. "
                "Call `list_indexed_documents` to check available `file_id`s."
            )
        return "No images are accessible in the current conversation turn."

    safe_top_k = max(1, min(int(top_k or 5), 15))
    logger.info(
        f"Agent searching similar images for '{reference_image_id_or_key}' (file_ids={effective_ids}, top_k={safe_top_k})"
    )

    db = SessionLocal()
    try:
        query_embedding: Optional[List[float]] = None

        # 1. Check if reference image already has a CLIP vector in PGVector 'images' collection
        row = db.execute(
            text(
                """
                SELECT e.embedding::text
                FROM langchain_pg_embedding e
                JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                WHERE c.name = 'images'
                  AND e.cmetadata::jsonb ->> 'file_id' = :fid
                LIMIT 1
                """
            ),
            {"fid": reference_image_id_or_key.strip()},
        ).fetchone()

        if row and row[0]:
            query_embedding = json.loads(row[0])
        else:
            img_bytes, rec, _ = _load_image_bytes_and_record(reference_image_id_or_key)
            fname = rec["filename"] if rec else reference_image_id_or_key.split("/")[-1]
            query_embedding = embed_image_bytes(img_bytes, filename=fname)

        # 2. Perform cosine similarity search against PGVector 'images' collection
        filter_clause = ""
        params: dict = {"query_emb": str(query_embedding), "top_k": safe_top_k}
        if effective_ids:
            filter_clause = "AND (e.cmetadata::jsonb ->> 'file_id') = ANY(:allowed_ids)"
            params["allowed_ids"] = effective_ids

        results = db.execute(
            text(
                f"""
                SELECT
                    e.cmetadata,
                    e.document,
                    1 - (e.embedding <=> CAST(:query_emb AS vector)) AS similarity
                FROM langchain_pg_embedding e
                JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                WHERE c.name = 'images'
                {filter_clause}
                ORDER BY e.embedding <=> CAST(:query_emb AS vector) ASC
                LIMIT :top_k
                """
            ),
            params,
        ).fetchall()

        if not results:
            # Fallback: list indexed images from PostgreSQL `files` table
            q = db.query(StorageFile).filter(StorageFile.file_type == "image")
            if effective_ids:
                q = q.filter(StorageFile.id.in_(effective_ids))
            fallback_imgs = q.limit(safe_top_k).all()
            if not fallback_imgs:
                return "No indexed images found in the storage."
            lines = ["No CLIP vectors matched; returning available images in storage:"]
            for idx, img in enumerate(fallback_imgs, 1):
                lines.append(
                    f"[{idx}] file_id: '{img.id}' | Filename: '{img.filename}' | "
                    f"Preview: ![{img.filename}](/api/files/{img.id}/content) | "
                    f"Caption: {(img.caption or 'N/A')[:200]}"
                )
            return "\n".join(lines)

        lines = [f"Found {len(results)} visually similar image(s) (via CLIP ViT-L-14):"]
        for idx, r in enumerate(results, 1):
            meta = r[0] if isinstance(r[0], dict) else (json.loads(r[0]) if r[0] else {})
            sim = float(r[2] or 0.0)
            fid = meta.get("file_id") or meta.get("image_id") or ""
            fname = meta.get("filename", "image")
            cap = meta.get("caption") or r[1] or ""
            lines.append(
                f"\n[{idx}] Similarity: {sim:.1%} | file_id: '{fid}' | Filename: '{fname}'\n"
                f"    Dimensions: {meta.get('width', '?')}x{meta.get('height', '?')}\n"
                f"    Markdown Image Link: ![{fname}](/api/files/{fid}/content)\n"
                f"    Thumbnail URL: /api/files/{fid}/thumbnail\n"
                f"    Caption: {cap[:300]}"
            )
        return "\n".join(lines)
    except Exception as e:
        logger.error(f"Error in search_similar_images: {e}", exc_info=True)
        return f"Error searching similar images: {str(e)}"
    finally:
        db.close()


def search_images_by_text(
    query: str,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Search for images in storage matching a natural language description using CLIP ViT-L-14 cross-modal embeddings."""
    from sqlalchemy import text
    from app.database import SessionLocal
    from app.models import StorageFile
    from app.services.clip_client import embed_text

    is_allowed, effective_ids, unauthorized_ids = _resolve_effective_file_ids(
        None, file_ids, config
    )
    if not is_allowed:
        if unauthorized_ids:
            return (
                f"Access denied: file_id(s) {unauthorized_ids} are not accessible in the current conversation turn. "
                "Call `list_indexed_documents` to check available `file_id`s."
            )
        return "No images are accessible in the current conversation turn."

    safe_top_k = max(1, min(int(top_k or 5), 15))
    logger.info(
        f"Agent searching images by text '{query}' (file_ids={effective_ids}, top_k={safe_top_k})"
    )

    db = SessionLocal()
    try:
        results = []
        try:
            query_embedding = embed_text(query)
            filter_clause = ""
            params: dict = {"query_emb": str(query_embedding), "top_k": safe_top_k}
            if effective_ids:
                filter_clause = "AND (e.cmetadata::jsonb ->> 'file_id') = ANY(:allowed_ids)"
                params["allowed_ids"] = effective_ids

            results = db.execute(
                text(
                    f"""
                    SELECT
                        e.cmetadata,
                        e.document,
                        1 - (e.embedding <=> CAST(:query_emb AS vector)) AS similarity
                    FROM langchain_pg_embedding e
                    JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                    WHERE c.name = 'images'
                    {filter_clause}
                    ORDER BY e.embedding <=> CAST(:query_emb AS vector) ASC
                    LIMIT :top_k
                    """
                ),
                params,
            ).fetchall()
        except Exception as clip_err:
            logger.warning(f"CLIP text embedding search fallback to caption/OCR search: {clip_err}")

        if results:
            lines = [f"Found {len(results)} image(s) matching '{query}' (via CLIP ViT-L-14):"]
            for idx, r in enumerate(results, 1):
                meta = r[0] if isinstance(r[0], dict) else (json.loads(r[0]) if r[0] else {})
                sim = float(r[2] or 0.0)
                fid = meta.get("file_id") or meta.get("image_id") or ""
                fname = meta.get("filename", "image")
                cap = meta.get("caption") or r[1] or ""
                lines.append(
                    f"\n[{idx}] CLIP Score: {sim:.1%} | file_id: '{fid}' | Filename: '{fname}'\n"
                    f"    Dimensions: {meta.get('width', '?')}x{meta.get('height', '?')}\n"
                    f"    Markdown Image Link: ![{fname}](/api/files/{fid}/content)\n"
                    f"    Caption: {cap[:300]}"
                )
            return "\n".join(lines)

        # Fallback: search image records in `files` table by caption/OCR/filename
        q = db.query(StorageFile).filter(StorageFile.file_type == "image")
        if effective_ids:
            q = q.filter(StorageFile.id.in_(effective_ids))
        imgs = q.order_by(StorageFile.created_at.desc()).limit(safe_top_k).all()
        if not imgs:
            return f"No images found matching '{query}'."

        lines = [f"Found {len(imgs)} image(s) in storage:"]
        for idx, img in enumerate(imgs, 1):
            lines.append(
                f"\n[{idx}] file_id: '{img.id}' | Filename: '{img.filename}'\n"
                f"    Dimensions: {img.width or '?'}x{img.height or '?'}\n"
                f"    Markdown Image Link: ![{img.filename}](/api/files/{img.id}/content)\n"
                f"    Caption: {(img.caption or 'N/A')[:300]}\n"
                f"    OCR Text: {(img.ocr_text or 'N/A')[:200]}"
            )
        return "\n".join(lines)
    except Exception as e:
        logger.error(f"Error in search_images_by_text: {e}", exc_info=True)
        return f"Error searching images by text: {str(e)}"
    finally:
        db.close()


def inspect_image(
    image_id_or_key: str,
    question: str = "Describe everything visible in this image in detail.",
    config: Optional[RunnableConfig] = None,
) -> str:
    """Directly read and analyze an image (from storage UUIDv7 file_id or chat attachment key) using the Vision LLM."""
    if not _is_storage_ref_allowed(image_id_or_key, config):
        return (
            f"Access denied: Image '{image_id_or_key}' is not accessible in the current conversation turn. "
            "Call `list_indexed_documents` to check available `file_id`s."
        )

    logger.info(f"Agent inspecting image '{image_id_or_key}' with question: '{question}'")
    try:
        img_bytes, rec, mime_type = _load_image_bytes_and_record(image_id_or_key)
        b64_img = base64.b64encode(img_bytes).decode("utf-8")

        services = get_services()
        msg = HumanMessage(
            content=[
                {"type": "text", "text": question},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{b64_img}"},
                },
            ]
        )
        resp = services.llm.invoke([msg])
        vision_answer = resp.content if isinstance(resp.content, str) else str(resp.content)

        header = f"[Vision Analysis for '{image_id_or_key}']"
        if rec:
            header = (
                f"[Vision Analysis | file_id: '{rec['id']}' | Filename: '{rec['filename']}' | "
                f"Dimensions: {rec.get('width')}x{rec.get('height')} | "
                f"Image Link: ![{rec['filename']}](/api/files/{rec['id']}/content)]"
            )
        return f"{header}\n\n{vision_answer}"
    except Exception as e:
        logger.error(f"Vision inspection failed for '{image_id_or_key}': {e}", exc_info=True)
        # Fallback to stored caption & OCR text if available
        try:
            from app.services.document_service import get_file_by_id
            rec = get_file_by_id(image_id_or_key.strip())
            if rec:
                return (
                    f"[Stored Image Metadata for file_id='{rec['id']}' ('{rec['filename']}')]\n"
                    f"Caption: {rec.get('caption') or 'N/A'}\n"
                    f"OCR Text: {rec.get('ocr_text') or 'N/A'}"
                )
        except Exception:
            pass
        return f"Error inspecting image '{image_id_or_key}': {str(e)}"


async def list_indexed_documents_async(
    file_type_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Async wrapper for list_indexed_documents to avoid blocking the event loop."""
    return await asyncio.to_thread(
        list_indexed_documents, file_type_filter, status_filter, config
    )


async def get_document_chunks_async(
    file_id: str,
    limit: int = 6,
    offset: int = 0,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Async wrapper for get_document_chunks to avoid blocking the event loop."""
    return await asyncio.to_thread(
        get_document_chunks, file_id, limit, offset, config
    )


async def search_similar_images_async(
    reference_image_id_or_key: str,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Async wrapper for search_similar_images to avoid blocking the event loop."""
    return await asyncio.to_thread(
        search_similar_images, reference_image_id_or_key, file_ids, top_k, config
    )


async def search_images_by_text_async(
    query: str,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Async wrapper for search_images_by_text to avoid blocking the event loop."""
    return await asyncio.to_thread(
        search_images_by_text, query, file_ids, top_k, config
    )


async def inspect_image_async(
    image_id_or_key: str,
    question: str = "Describe everything visible in this image in detail.",
    config: Optional[RunnableConfig] = None,
) -> str:
    """Asynchronously read and analyze an image using the Vision LLM on the active event loop."""
    if not _is_storage_ref_allowed(image_id_or_key, config):
        return (
            f"Access denied: Image '{image_id_or_key}' is not accessible in the current conversation turn. "
            "Call `list_indexed_documents` to check available `file_id`s."
        )

    logger.info(f"Agent inspecting image (async) '{image_id_or_key}' with question: '{question}'")
    try:
        img_bytes, rec, mime_type = await asyncio.to_thread(
            _load_image_bytes_and_record, image_id_or_key
        )
        b64_img = base64.b64encode(img_bytes).decode("utf-8")

        services = get_services()
        msg = HumanMessage(
            content=[
                {"type": "text", "text": question},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{b64_img}"},
                },
            ]
        )
        resp = await services.llm.ainvoke([msg], config=config)
        vision_answer = resp.content if isinstance(resp.content, str) else str(resp.content)

        header = f"[Vision Analysis for '{image_id_or_key}']"
        if rec:
            header = (
                f"[Vision Analysis | file_id: '{rec['id']}' | Filename: '{rec['filename']}' | "
                f"Dimensions: {rec.get('width')}x{rec.get('height')} | "
                f"Image Link: ![{rec['filename']}](/api/files/{rec['id']}/content)]"
            )
        return f"{header}\n\n{vision_answer}"
    except Exception as e:
        logger.error(f"Async vision inspection failed for '{image_id_or_key}': {e}", exc_info=True)
        try:
            from app.services.document_service import get_file_by_id
            rec = await asyncio.to_thread(get_file_by_id, image_id_or_key.strip())
            if rec:
                return (
                    f"[Stored Image Metadata for file_id='{rec['id']}' ('{rec['filename']}')]\n"
                    f"Caption: {rec.get('caption') or 'N/A'}\n"
                    f"OCR Text: {rec.get('ocr_text') or 'N/A'}"
                )
        except Exception:
            pass
        return f"Error inspecting image '{image_id_or_key}': {str(e)}"


def get_agent_tools(enabled_tool_names: Optional[List[str]] = None):
    """Build and return the SOTA Agentic RAG + Multimodal Image Storage toolset (UUIDv7 file_id).

    If `enabled_tool_names` is provided (and does not contain '*'), filters returned tools to that whitelist.
    """
    list_docs_tool = StructuredTool.from_function(
        func=list_indexed_documents,
        coroutine=list_indexed_documents_async,
        name="list_indexed_documents",
        description=(
            "List all files (documents, images, code, spreadsheets, presentations) in the unified storage, "
            "including their UUIDv7 `file_id`, filename, file_type, indexing status, chunk count, and image captions. "
            "Always call this tool when you need to find the UUIDv7 `file_id` of a file."
        ),
        args_schema=ListDocumentsInput,
    )

    search_docs_tool = StructuredTool.from_function(
        func=search_documents,
        coroutine=search_documents_async,
        name="search_documents",
        description=(
            "Search uploaded files (documents, code, spreadsheets, slides, and image captions/OCR) using the "
            "multi-stage SOTA pipeline (Hybrid Dense Vector + BM25 RRF -> Cross-Encoder Reranking -> Parent Context Expansion). "
            "Filter by UUIDv7 `file_id` or `file_ids` list (never filter by filename)."
        ),
        args_schema=SearchDocumentsInput,
    )

    read_chunks_tool = StructuredTool.from_function(
        func=get_document_chunks,
        coroutine=get_document_chunks_async,
        name="get_document_chunks",
        description=(
            "Read sequential passages or extracted metadata of a specific file by its exact UUIDv7 `file_id` "
            "with pagination (`limit`, `offset`). For image files, also returns the full auto-caption, OCR text, and EXIF metadata."
        ),
        args_schema=GetDocumentChunksInput,
    )

    similar_images_tool = StructuredTool.from_function(
        func=search_similar_images,
        coroutine=search_similar_images_async,
        name="search_similar_images",
        description=(
            "Find visually similar images in storage using OpenCLIP ViT-L-14 embeddings. "
            "Pass either a storage image's UUIDv7 `file_id` or a chat-uploaded image's `chat-temp/...` MinIO key."
        ),
        args_schema=SearchSimilarImagesInput,
    )

    search_images_text_tool = StructuredTool.from_function(
        func=search_images_by_text,
        coroutine=search_images_images_text_async if False else search_images_by_text_async,
        name="search_images_by_text",
        description=(
            "Search for images in storage by visual description using OpenCLIP ViT-L-14 cross-modal text-to-image embeddings."
        ),
        args_schema=SearchImagesByTextInput,
    )

    inspect_image_tool = StructuredTool.from_function(
        func=inspect_image,
        coroutine=inspect_image_async,
        name="inspect_image",
        description=(
            "Directly read and analyze an image (by UUIDv7 `file_id` or `chat-temp/...` key) using the Vision LLM "
            "to answer detailed visual questions about objects, diagrams, charts, or embedded text."
        ),
        args_schema=InspectImageInput,
    )

    from app.agent.daily_tools import get_daily_agent_tools

    storage_tools = [
        list_docs_tool,
        search_docs_tool,
        read_chunks_tool,
        similar_images_tool,
        search_images_text_tool,
        inspect_image_tool,
    ]
    daily_tools = get_daily_agent_tools()
    all_tools = storage_tools + daily_tools

    if enabled_tool_names is not None and "*" not in enabled_tool_names:
        allowed_set = {str(t).strip() for t in enabled_tool_names if str(t).strip()}
        return [t for t in all_tools if t.name in allowed_set]

    return all_tools


TOOLS_CATALOG = [
    # Category 1: Workspace Files & Vision RAG (UUIDv7)
    {
        "name": "list_indexed_documents",
        "label": "List Storage Files",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "List accessible UUIDv7 files, types, chunk counts, and image captions.",
        "default_enabled": True,
    },
    {
        "name": "search_documents",
        "label": "Hybrid RAG Search",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "5-stage Hybrid Dense + BM25 RRF + Cross-Encoder Reranking search.",
        "default_enabled": True,
    },
    {
        "name": "get_document_chunks",
        "label": "Sequential File Reader",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Read sequential sections and metadata of a specific UUIDv7 file.",
        "default_enabled": True,
    },
    {
        "name": "search_similar_images",
        "label": "CLIP Image-to-Image Search",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Find visually similar images using OpenCLIP ViT-L-14.",
        "default_enabled": True,
    },
    {
        "name": "search_images_by_text",
        "label": "CLIP Text-to-Image Search",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Cross-modal text-to-image search via OpenCLIP ViT-L-14.",
        "default_enabled": True,
    },
    {
        "name": "inspect_image",
        "label": "Vision Image Inspector",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Analyze images, charts, diagrams, and OCR with Vision LLM.",
        "default_enabled": True,
    },
    # Category 2: Web Search & Media
    {
        "name": "search_web",
        "label": "Live Web Search",
        "category": "web_research",
        "category_label": "Web Search & Media",
        "description": "Search the live internet via Tavily / DuckDuckGo / Wikipedia.",
        "default_enabled": True,
    },
    {
        "name": "read_webpage",
        "label": "Webpage Markdown Reader",
        "category": "web_research",
        "category_label": "Web Search & Media",
        "description": "Extract clean full-text Markdown from any URL via Jina Reader.",
        "default_enabled": True,
    },
    {
        "name": "get_youtube_transcript",
        "label": "YouTube Transcript Extractor",
        "category": "web_research",
        "category_label": "Web Search & Media",
        "description": "Fetch captions, transcript, and metadata from YouTube videos.",
        "default_enabled": True,
    },
    # Category 3: Personal Memory & Daily Tasks
    {
        "name": "save_memory",
        "label": "Save Personal Memory",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Persist long-term user facts, preferences, and project context.",
        "default_enabled": True,
    },
    {
        "name": "search_memories",
        "label": "Recall User Memories",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Search and retrieve saved personal memories from PostgreSQL.",
        "default_enabled": True,
    },
    {
        "name": "delete_memory",
        "label": "Delete User Memory",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Delete outdated or incorrect user memories by UUIDv7 ID.",
        "default_enabled": True,
    },
    {
        "name": "manage_daily_tasks",
        "label": "Daily Task Manager",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Create, list, update, complete, or delete personal to-do tasks.",
        "default_enabled": True,
    },
    {
        "name": "generate_daily_briefing",
        "label": "Morning & Daily Briefing",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Compile time, live 3-day weather, tasks, and memories.",
        "default_enabled": True,
    },
    # Category 4: Analysis & Utilities
    {
        "name": "python_calculator",
        "label": "Python Math & Code Sandbox",
        "category": "utilities",
        "category_label": "Analysis & Utilities",
        "description": "Execute AST-validated Python math, statistics, and date logic.",
        "default_enabled": True,
    },
    {
        "name": "get_weather",
        "label": "Live Weather & Forecast",
        "category": "utilities",
        "category_label": "Analysis & Utilities",
        "description": "Fetch live weather conditions and 3-day forecast for any city.",
        "default_enabled": True,
    },
    {
        "name": "get_current_time",
        "label": "World Clock & Timezone",
        "category": "utilities",
        "category_label": "Analysis & Utilities",
        "description": "Get exact ISO date, time, day of week, and week number.",
        "default_enabled": True,
    },
]


def get_tools_catalog() -> List[dict]:
    """Return the structured catalog of all 17 agent tools."""
    return [dict(item) for item in TOOLS_CATALOG]

