"""Agent tools for Unified Storage Document & Hybrid RAG Search (UUIDv7 file_id)."""

import asyncio
import json
import logging
from typing import Any, List, Optional

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, ConfigDict, Field

from app.agent.context_optimizer import _passage_locator, format_passages_xml
from app.services.citation_context import (
    extract_citations_from_sources,
    set_turn_citations,
)
from app.agent.tools.scope import (
    _get_turn_scope,
    _get_turn_user_id,
    _resolve_effective_file_ids,
)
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
    """Input schema for the multi-stage hybrid file search tool across all active files in the conversation turn."""

    model_config = ConfigDict(extra="ignore")

    query: str = Field(
        description=(
            "A clear, specific search query or sub-question to retrieve relevant passages "
            "across all active files in this conversation (including documents, code, spreadsheets, presentations, and image captions/OCR) "
            "via Hybrid (Dense + BM25 RRF) Search and Cross-Encoder Reranking."
        )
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


def list_indexed_documents(
    file_type_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    config: RunnableConfig = None,
) -> str:
    """List accessible uploaded files in the unified storage along with their UUIDv7 file_id, type, status, chunk count, and metadata."""
    from app.services.document_service import list_documents

    is_scoped, allowed_ids = _get_turn_scope(config)
    turn_user_id = _get_turn_user_id(config)
    logger.info(
        f"Agent is listing storage files (file_type={file_type_filter}, status={status_filter}, "
        f"is_scoped={is_scoped}, allowed_count={len(allowed_ids)}, user_id={turn_user_id})"
    )
    try:
        if is_scoped and not allowed_ids:
            return "No files found in the storage."

        list_kwargs = {
            "file_type": file_type_filter,
            "status": status_filter,
            "file_ids": allowed_ids if is_scoped else None,
        }
        if turn_user_id:
            list_kwargs["user_id"] = turn_user_id

        docs = list_documents(**list_kwargs)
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


async def list_indexed_documents_async(
    file_type_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    config: RunnableConfig = None,
) -> str:
    """Async wrapper for list_indexed_documents to avoid blocking the event loop."""
    return await asyncio.to_thread(
        list_indexed_documents, file_type_filter, status_filter, config
    )


def _fallback_search_storage_files(
    query: str,
    effective_ids: Optional[List[str]],
    top_k: int,
    user_id: Optional[str] = None,
) -> List[dict]:
    """Fallback keyword/passage search over StorageFile extracted_text/content_preview when PGVector has no chunks yet."""
    from app.services.document_service import list_documents

    list_kwargs = {"file_ids": effective_ids}
    if user_id:
        list_kwargs["user_id"] = user_id
    docs = list_documents(**list_kwargs)
    if not docs:
        return []

    query_terms = [t.lower() for t in (query or "").split() if len(t.strip()) >= 2]
    scored_sources: List[dict] = []
    for d in docs:
        meta = d.get("extracted_metadata") or {}
        full_text = (
            meta.get("extracted_text")
            or meta.get("content_preview")
            or d.get("ocr_text")
            or d.get("caption")
            or ""
        )
        if not full_text.strip():
            continue
        chunk_size = 1200
        step = 1000
        for idx, start in enumerate(range(0, len(full_text), step)):
            piece = full_text[start : start + chunk_size].strip()
            if not piece:
                continue
            low = piece.lower()
            hits = sum(1 for t in query_terms if t in low) if query_terms else 1
            score = round(min(0.95, 0.45 + 0.1 * hits), 3)
            scored_sources.append(
                {
                    "content": piece,
                    "score": score,
                    " _hits": hits,
                    "metadata": {
                        "file_id": d["id"],
                        "filename": d.get("filename", ""),
                        "file_type": d.get("file_type", "document"),
                        "chunk_id": idx,
                    },
                }
            )
    scored_sources.sort(key=lambda x: (x.get(" _hits", 0), x.get("score", 0.0)), reverse=True)
    for item in scored_sources:
        item.pop(" _hits", None)
    return scored_sources[:top_k]


def _format_search_documents_result(
    res: dict,
    query: str,
    effective_ids: Optional[List[str]],
    top_k: int = 5,
    user_id: Optional[str] = None,
) -> str:
    sources = res.get("sources", []) if isinstance(res, dict) else []
    answer = (res.get("answer", "") if isinstance(res, dict) else "").strip()
    meta = (res.get("retrieval_metadata", {}) if isinstance(res, dict) else {}) or {}

    if not sources and not answer:
        fallback_sources = _fallback_search_storage_files(
            query=query,
            effective_ids=effective_ids,
            top_k=top_k,
            user_id=user_id,
        )
        if fallback_sources:
            sources = fallback_sources
            meta = {"retrieval_time_ms": 5, "reranker": "storage_text_fallback"}

    if res.get("status") == "error" and not sources:
        return f"Query: '{query}'. Error searching files: {res.get('error')}"

    if not sources and not answer:
        filter_note = f" (filtered by file_ids={effective_ids})" if effective_ids else ""
        return f"Query: '{query}'{filter_note}. Result: No relevant passages found."

    if sources:
        # Document Grading Step via Gemini Decisions API (Zero output tokens, fast relevance filter)
        try:
            from app.services.decision_service import grade_document_chunks_sync

            graded = grade_document_chunks_sync(
                query=query,
                sources=sources,
                user_id=user_id,
            )
            if graded:
                sources = graded
        except Exception as grade_err:
            logger.debug(f"Document grading step skipped: {grade_err}")

        passages_for_format = []
        for idx, src in enumerate(sources, start=1):
            p_copy = dict(src)
            p_copy["original_id"] = idx
            passages_for_format.append(p_copy)

        try:
            citations = extract_citations_from_sources(passages_for_format)
            set_turn_citations(citations)
        except Exception as cit_err:
            logger.debug(f"Failed to extract citations for turn context: {cit_err}")

        return format_passages_xml(
            passages=passages_for_format,
            query=query,
            latency_ms=meta.get("retrieval_time_ms", 0),
            filter_file_ids=effective_ids,
            reranker=meta.get("reranker"),
            apply_lost_in_the_middle=True,
            include_scores=False,
        )

    return answer


def search_documents(
    query: str,
    top_k: int = 5,
    config: RunnableConfig = None,
    **kwargs: Any,
) -> str:
    """Search the unified knowledge base across all active files in the conversation turn using SOTA Hybrid (Dense + BM25 RRF) + Cross-Encoder Reranking."""
    services = get_services()
    is_scoped, allowed_ids = _get_turn_scope(config)
    if is_scoped and not allowed_ids:
        return "No files are accessible in the current conversation turn."

    explicit_file_id = kwargs.get("file_id")
    explicit_file_ids = kwargs.get("file_ids")
    if explicit_file_id or explicit_file_ids:
        is_allowed, effective_ids, unauthorized_ids = _resolve_effective_file_ids(
            explicit_file_id, explicit_file_ids, config
        )
        if not is_allowed:
            if unauthorized_ids:
                return (
                    f"Access denied: file_id(s) {unauthorized_ids} are not accessible in the current conversation turn. "
                    "Search automatically operates across all active files without specifying file_id."
                )
            return "No files are accessible in the current conversation turn."
    else:
        effective_ids = list(allowed_ids) if (is_scoped and allowed_ids) else None

    safe_top_k = max(1, min(int(top_k or 5), 15))
    turn_user_id = _get_turn_user_id(config)

    logger.info(
        f"Agent is searching active storage files for: '{query}' (active_file_ids={effective_ids}, top_k={safe_top_k})"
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
        return _format_search_documents_result(
            res, query, effective_ids, top_k=safe_top_k, user_id=turn_user_id
        )
    except Exception as e:
        logger.error(f"Error querying vector store: {e}", exc_info=True)
        fallback_res = {"status": "error", "error": str(e), "sources": []}
        return _format_search_documents_result(
            fallback_res, query, effective_ids, top_k=safe_top_k, user_id=turn_user_id
        )


async def search_documents_async(
    query: str,
    top_k: int = 5,
    config: RunnableConfig = None,
    **kwargs: Any,
) -> str:
    """Async version of search_documents to run natively on the active event loop across all active turn files."""
    services = get_services()
    is_scoped, allowed_ids = _get_turn_scope(config)
    if is_scoped and not allowed_ids:
        return "No files are accessible in the current conversation turn."

    explicit_file_id = kwargs.get("file_id")
    explicit_file_ids = kwargs.get("file_ids")
    if explicit_file_id or explicit_file_ids:
        is_allowed, effective_ids, unauthorized_ids = _resolve_effective_file_ids(
            explicit_file_id, explicit_file_ids, config
        )
        if not is_allowed:
            if unauthorized_ids:
                return (
                    f"Access denied: file_id(s) {unauthorized_ids} are not accessible in the current conversation turn. "
                    "Search automatically operates across all active files without specifying file_id."
                )
            return "No files are accessible in the current conversation turn."
    else:
        effective_ids = list(allowed_ids) if (is_scoped and allowed_ids) else None

    safe_top_k = max(1, min(int(top_k or 5), 15))
    turn_user_id = _get_turn_user_id(config)

    logger.info(
        f"Agent is searching active storage files (async) for: '{query}' (active_file_ids={effective_ids}, top_k={safe_top_k})"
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
        return await asyncio.to_thread(
            _format_search_documents_result,
            res,
            query,
            effective_ids,
            safe_top_k,
            turn_user_id,
        )
    except Exception as e:
        logger.error(f"Error querying vector store (async): {e}", exc_info=True)
        fallback_res = {"status": "error", "error": str(e), "sources": []}
        return await asyncio.to_thread(
            _format_search_documents_result,
            fallback_res,
            query,
            effective_ids,
            safe_top_k,
            turn_user_id,
        )


def get_document_chunks(
    file_id: str,
    limit: int = 6,
    offset: int = 0,
    config: RunnableConfig = None,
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
                "fetch_limit": safe_limit * 4,
                "offset": safe_offset,
            },
        ).fetchall()

        if not rows and resolved_name:
            sql_fallback = text(
                """
                SELECT
                    e.document,
                    e.cmetadata
                FROM langchain_pg_embedding e
                JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                WHERE c.name = 'documents'
                  AND e.cmetadata::jsonb ->> 'filename' = :filename
                  AND (e.cmetadata::jsonb ->> 'file_id' IS NULL OR e.cmetadata::jsonb ->> 'file_id' = '')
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
                sql_fallback,
                {
                    "filename": resolved_name,
                    "fetch_limit": safe_limit * 4,
                    "offset": safe_offset,
                },
            ).fetchall()

        if not rows and image_header_parts:
            return "\n\n".join(image_header_parts)

        if not rows and file_rec is not None:
            # Fallback to synchronously extracted text in StorageFile.extracted_metadata or MinIO bytes
            meta_dict = file_rec.extracted_metadata if isinstance(file_rec.extracted_metadata, dict) else {}
            fallback_text = (
                meta_dict.get("extracted_text")
                or meta_dict.get("content_preview")
                or getattr(file_rec, "ocr_text", None)
                or ""
            )
            if not fallback_text and getattr(file_rec, "minio_key", None) and getattr(file_rec, "file_type", "") != "image":
                try:
                    from app.services.file_storage import extract_file_text_preview_sync, get_file_from_minio

                    raw_bytes = get_file_from_minio(file_rec.minio_key)
                    sync_meta = extract_file_text_preview_sync(
                        file_bytes=raw_bytes,
                        filename=resolved_name,
                        file_type=getattr(file_rec, "file_type", "document") or "document",
                        ext=getattr(file_rec, "extension", "") or "",
                    )
                    fallback_text = sync_meta.get("extracted_text") or sync_meta.get("content_preview") or ""
                except Exception:
                    pass

            if fallback_text and fallback_text.strip():
                chunk_size = 1500
                all_chunks = [
                    fallback_text[i : i + chunk_size].strip()
                    for i in range(0, len(fallback_text), chunk_size)
                    if fallback_text[i : i + chunk_size].strip()
                ]
                sliced = all_chunks[safe_offset : safe_offset + safe_limit]
                if sliced:
                    passages = [
                        f"[file_id: {resolved_id} | File: {resolved_name} | Section/Chunk #{safe_offset + i}]\n{chunk}"
                        for i, chunk in enumerate(sliced)
                    ]
                    header = (
                        f"Sequential passages from file_id='{resolved_id}' ('{resolved_name}') "
                        f"(showing {len(passages)} passage(s) starting from offset {safe_offset}):"
                    )
                    return header + "\n\n---\n\n".join([""] + passages)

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
                loc_meta = meta.get("parent_locator") if isinstance(meta.get("parent_locator"), dict) else meta
            else:
                content = doc_text.strip()
                idx_label = meta.get("chunk_index", meta.get("chunk_id", len(passages)))
                loc_meta = meta

            locator = _passage_locator(loc_meta)
            loc_label = f" | {locator}" if locator else ""
            passages.append(
                f"[file_id: {resolved_id} | File: {resolved_name} | Section/Chunk #{idx_label}{loc_label}]\n{content}"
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


async def get_document_chunks_async(
    file_id: str,
    limit: int = 6,
    offset: int = 0,
    config: RunnableConfig = None,
) -> str:
    """Async wrapper for get_document_chunks to avoid blocking the event loop."""
    return await asyncio.to_thread(
        get_document_chunks, file_id, limit, offset, config
    )
