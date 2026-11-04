"""HTTP client for the OpenCLIP ViT-L-14 Embedding microservice."""

import io
import logging
from typing import List, Optional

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
