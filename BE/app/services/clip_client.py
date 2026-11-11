"""HTTP client for the OpenCLIP ViT-L-14 Embedding microservice."""

import io
import logging
from typing import Any, List, Optional

import httpx
from app.config import settings

logger = logging.getLogger("BE.services.clip_client")

_client: Optional[httpx.Client] = None


def _get_client(base_url: Optional[str] = None) -> httpx.Client:
    global _client
    url = base_url or settings.clip_service_url
    if _client is None or str(_client.base_url).rstrip("/") != url.rstrip("/"):
        _client = httpx.Client(
            base_url=url,
            timeout=60.0,
        )
    return _client


def embed_image_bytes(
    image_bytes: bytes,
    filename: str = "image.jpg",
    base_url: Optional[str] = None,
) -> List[float]:
    """Encode image bytes into a 768-dim CLIP ViT-L-14 vector via the CLIP microservice."""
    client = _get_client(base_url=base_url)
    files = {"file": (filename, io.BytesIO(image_bytes), "image/jpeg")}
    resp = client.post("/v1/embeddings/image", files=files)
    resp.raise_for_status()
    return resp.json()["embedding"]


def embed_text(text: str, base_url: Optional[str] = None) -> List[float]:
    """Encode a text query into the shared 768-dim CLIP ViT-L-14 vector space."""
    client = _get_client(base_url=base_url)
    resp = client.post("/v1/embeddings/text", json={"text": text})
    resp.raise_for_status()
    return resp.json()["embedding"]


def embed_text_batch(texts: List[str], base_url: Optional[str] = None) -> List[List[float]]:
    """Batch encode multiple text labels into the shared 768-dim CLIP vector space."""
    client = _get_client(base_url=base_url)
    resp = client.post("/v1/embeddings/text/batch", json={"texts": texts})
    resp.raise_for_status()
    return resp.json()["embeddings"]


def store_clip_vector_sync(
    file_id: str,
    filename: str,
    minio_key: str,
    thumbnail_key: Optional[str],
    width: Optional[int],
    height: Optional[int],
    mime_type: str,
    file_bytes: bytes,
    db: Any,
    caption: str = "",
    tags: Optional[List[str]] = None,
    base_url: Optional[str] = None,
) -> bool:
    """Synchronously compute CLIP ViT-L-14 vector and insert/update into PGVector 'images' collection."""
    import json
    import uuid
    from sqlalchemy import text

    embedding = embed_image_bytes(file_bytes, filename=filename, base_url=base_url)

    row = db.execute(
        text("SELECT uuid FROM langchain_pg_collection WHERE name = 'images'")
    ).fetchone()
    if row:
        collection_id = str(row[0])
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
                "name": "images",
                "meta": json.dumps({"model": "ViT-L-14", "dimensions": len(embedding)}),
            },
        )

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
        "thumbnail_key": thumbnail_key,
        "width": width,
        "height": height,
        "mime_type": mime_type,
        "caption": caption,
        "tags": tags or [],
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
    logger.info(f"Synchronously stored CLIP ViT-L-14 vector for image {file_id} ('{filename}').")
    return True

