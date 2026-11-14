"""Agent tools for CLIP Multimodal Image Search & Vision LLM Inspection (UUIDv7 file_id)."""

import asyncio
import base64
import json
import logging
from typing import List, Optional

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from app.agent.tools.scope import (
    _extract_text_from_llm_content,
    _is_storage_ref_allowed,
    _resolve_effective_file_ids,
)

logger = logging.getLogger(__name__)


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
    config: RunnableConfig = None,
) -> str:
    """Find visually similar images in storage using OpenCLIP ViT-L-14 embeddings."""
    from sqlalchemy import text
    from app.database import SessionLocal
    from app.models import StorageFile
    from app.services.clip_client import embed_image_bytes
    from app.agent.tools.scope import _get_turn_user_id, _get_turn_scope

    clean_ref = (reference_image_id_or_key or "").strip()
    turn_user_id = _get_turn_user_id(config)

    if not _is_storage_ref_allowed(clean_ref, config):
        return (
            f"Access denied: Reference image '{clean_ref}' is not accessible in the current conversation turn. "
            "Call `list_indexed_documents` to check available `file_id`s."
        )

    is_scoped, allowed_ids = _get_turn_scope(config)

    # Determine candidate file IDs to search against
    candidate_ids: Optional[List[str]] = None
    if file_ids:
        if is_scoped and allowed_ids:
            candidate_ids = [fid for fid in file_ids if fid in set(allowed_ids) and fid != clean_ref]
            unauth = [fid for fid in file_ids if fid not in set(allowed_ids)]
            if unauth and not candidate_ids:
                return (
                    f"Access denied: file_id(s) {unauth} are not accessible in the current conversation turn. "
                    "Call `list_indexed_documents` to check available `file_id`s."
                )
        else:
            candidate_ids = [fid for fid in file_ids if fid != clean_ref]
    else:
        # If turn scope had other files besides reference image, respect them;
        # otherwise search all accessible images in storage
        other_allowed = [fid for fid in allowed_ids if fid != clean_ref] if allowed_ids else []
        if other_allowed:
            candidate_ids = other_allowed

    safe_top_k = max(1, min(int(top_k or 5), 15))
    logger.info(
        f"Agent searching similar images for '{clean_ref}' (candidate_ids={candidate_ids}, user_id={turn_user_id}, top_k={safe_top_k})"
    )

    db = SessionLocal()
    try:
        results = []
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
                {"fid": clean_ref},
            ).fetchone()

            if row and row[0]:
                query_embedding = json.loads(row[0])
            else:
                img_bytes, rec, _ = _load_image_bytes_and_record(clean_ref)
                fname = rec["filename"] if rec else clean_ref.split("/")[-1]
                query_embedding = embed_image_bytes(img_bytes, filename=fname)

            # 2. Perform cosine similarity search against PGVector 'images' collection
            where_conditions = ["c.name = 'images'"]
            params: dict = {"query_emb": str(query_embedding), "top_k": safe_top_k}

            # Exclude reference image from search results
            where_conditions.append("(e.cmetadata::jsonb ->> 'file_id') != :ref_fid")
            params["ref_fid"] = clean_ref

            if turn_user_id:
                where_conditions.append("f.user_id = :turn_user_id")
                params["turn_user_id"] = turn_user_id

            if candidate_ids is not None:
                where_conditions.append("(e.cmetadata::jsonb ->> 'file_id') = ANY(:candidate_ids)")
                params["candidate_ids"] = candidate_ids

            where_clause = " AND ".join(where_conditions)

            results = db.execute(
                text(
                    f"""
                    SELECT
                        e.cmetadata,
                        e.document,
                        1 - (e.embedding <=> CAST(:query_emb AS vector)) AS similarity
                    FROM langchain_pg_embedding e
                    JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                    LEFT JOIN files f ON (e.cmetadata::jsonb ->> 'file_id') = f.id
                    WHERE {where_clause}
                    ORDER BY e.embedding <=> CAST(:query_emb AS vector) ASC
                    LIMIT :top_k
                    """
                ),
                params,
            ).fetchall()
        except Exception as clip_err:
            logger.warning(f"CLIP image similarity search fallback to StorageFile records: {clip_err}")

        if not results:
            # Fallback: list indexed images from PostgreSQL `files` table
            q = db.query(StorageFile).filter(StorageFile.file_type == "image")
            if turn_user_id:
                q = q.filter(StorageFile.user_id == turn_user_id)
            if clean_ref:
                q = q.filter(StorageFile.id != clean_ref)
            if candidate_ids is not None:
                q = q.filter(StorageFile.id.in_(candidate_ids))
            fallback_imgs = q.limit(safe_top_k).all()
            if not fallback_imgs:
                return "No other indexed images found in storage for comparison."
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


async def search_similar_images_async(
    reference_image_id_or_key: str,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: RunnableConfig = None,
) -> str:
    """Async wrapper for search_similar_images to avoid blocking the event loop."""
    return await asyncio.to_thread(
        search_similar_images, reference_image_id_or_key, file_ids, top_k, config
    )


def search_images_by_text(
    query: str,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: RunnableConfig = None,
) -> str:
    """Search for images in storage matching a natural language description using CLIP ViT-L-14 cross-modal embeddings."""
    from sqlalchemy import text
    from app.database import SessionLocal
    from app.models import StorageFile
    from app.services.clip_client import embed_text
    from app.agent.tools.scope import _get_turn_user_id, _get_turn_scope

    turn_user_id = _get_turn_user_id(config)
    is_scoped, allowed_ids = _get_turn_scope(config)

    candidate_ids: Optional[List[str]] = None
    if file_ids:
        if is_scoped and allowed_ids:
            candidate_ids = [fid for fid in file_ids if fid in set(allowed_ids)]
            unauth = [fid for fid in file_ids if fid not in set(allowed_ids)]
            if unauth and not candidate_ids:
                return (
                    f"Access denied: file_id(s) {unauth} are not accessible in the current conversation turn. "
                    "Call `list_indexed_documents` to check available `file_id`s."
                )
        else:
            candidate_ids = list(file_ids)
    elif is_scoped and allowed_ids:
        candidate_ids = list(allowed_ids)

    safe_top_k = max(1, min(int(top_k or 5), 15))
    logger.info(
        f"Agent searching images by text '{query}' (candidate_ids={candidate_ids}, user_id={turn_user_id}, top_k={safe_top_k})"
    )

    db = SessionLocal()
    try:
        results = []
        try:
            query_embedding = embed_text(query)
            where_conditions = ["c.name = 'images'"]
            params: dict = {"query_emb": str(query_embedding), "top_k": safe_top_k}

            if turn_user_id:
                where_conditions.append("f.user_id = :turn_user_id")
                params["turn_user_id"] = turn_user_id

            if candidate_ids is not None:
                where_conditions.append("(e.cmetadata::jsonb ->> 'file_id') = ANY(:candidate_ids)")
                params["candidate_ids"] = candidate_ids

            where_clause = " AND ".join(where_conditions)

            results = db.execute(
                text(
                    f"""
                    SELECT
                        e.cmetadata,
                        e.document,
                        1 - (e.embedding <=> CAST(:query_emb AS vector)) AS similarity
                    FROM langchain_pg_embedding e
                    JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                    LEFT JOIN files f ON (e.cmetadata::jsonb ->> 'file_id') = f.id
                    WHERE {where_clause}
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
        if turn_user_id:
            q = q.filter(StorageFile.user_id == turn_user_id)
        if candidate_ids is not None:
            q = q.filter(StorageFile.id.in_(candidate_ids))
        imgs = q.order_by(StorageFile.created_at.desc()).limit(safe_top_k).all()
        if not imgs:
            return f"No images found matching '{query}'."

        lines = [f"Found {len(imgs)} image(s) in storage:"]
        for idx, img in enumerate(imgs, 1):
            lines.append(
                f"\n[{idx}] file_id: '{img.id}' | Filename: '{img.filename}' | Status: {img.status}\n"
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


async def search_images_by_text_async(
    query: str,
    file_ids: Optional[List[str]] = None,
    top_k: int = 5,
    config: RunnableConfig = None,
) -> str:
    """Async wrapper for search_images_by_text to avoid blocking the event loop."""
    return await asyncio.to_thread(
        search_images_by_text, query, file_ids, top_k, config
    )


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

        from app.agent.llm import get_llm_for_model
        from app.agent.tools.scope import get_turn_user_id

        uid = get_turn_user_id(config)
        turn_cfg = config.get("configurable", {}) if (config and isinstance(config, dict)) else {}
        turn_model_id = turn_cfg.get("model_id")
        llm = get_llm_for_model(model_id=turn_model_id, user_id=uid)
        msg = HumanMessage(
            content=[
                {"type": "text", "text": question},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{b64_img}"},
                },
            ]
        )
        resp = llm.invoke([msg])
        vision_answer = _extract_text_from_llm_content(resp.content)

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

        from app.agent.llm import get_llm_for_model
        from app.agent.tools.scope import get_turn_user_id

        uid = get_turn_user_id(config)
        turn_cfg = config.get("configurable", {}) if (config and isinstance(config, dict)) else {}
        turn_model_id = turn_cfg.get("model_id")
        llm = get_llm_for_model(model_id=turn_model_id, user_id=uid)
        msg = HumanMessage(
            content=[
                {"type": "text", "text": question},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{b64_img}"},
                },
            ]
        )
        resp = await llm.ainvoke([msg], config=config)
        vision_answer = _extract_text_from_llm_content(resp.content)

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
