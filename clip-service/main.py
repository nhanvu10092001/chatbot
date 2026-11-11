"""CLIP Embedding Microservice — encodes images and text into a shared 768-dim vector space (ViT-L-14)."""

import io
import logging
import os
from contextlib import asynccontextmanager
from typing import List

import open_clip
import torch
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from pydantic import BaseModel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("clip-service")

_model = None
_preprocess = None
_tokenizer = None
_device = None

MODEL_NAME = os.getenv("CLIP_MODEL", "ViT-L-14")
PRETRAINED = os.getenv("CLIP_PRETRAINED", "openai")
EMBEDDING_DIM = 768


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load OpenCLIP ViT-L-14 model on startup."""
    global _model, _preprocess, _tokenizer, _device, EMBEDDING_DIM
    if torch.cuda.is_available():
        _device = "cuda"
    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        _device = "mps"
    else:
        _device = "cpu"

    logger.info(f"Loading OpenCLIP model '{MODEL_NAME}' (pretrained='{PRETRAINED}') on {_device}...")
    _model, _, _preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME, pretrained=PRETRAINED, device=_device
    )
    _tokenizer = open_clip.get_tokenizer(MODEL_NAME)
    _model.eval()

    # Determine actual output dimension dynamically
    with torch.no_grad():
        dummy = torch.zeros(1, 3, 224, 224, device=_device)
        feat = _model.encode_image(dummy)
        EMBEDDING_DIM = int(feat.shape[-1])

    logger.info(f"CLIP model loaded ready. Embedding dimension: {EMBEDDING_DIM}")
    yield


app = FastAPI(title="OpenCLIP ViT-L-14 Embedding Service", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_private_network=True,
)


class TextEmbeddingRequest(BaseModel):
    text: str


class TextBatchRequest(BaseModel):
    texts: List[str]


class EmbeddingResponse(BaseModel):
    embedding: List[float]
    dimensions: int
    model: str


class BatchEmbeddingResponse(BaseModel):
    embeddings: List[List[float]]
    dimensions: int
    model: str


def _encode_pil_image(image: Image.Image) -> List[float]:
    image_rgb = image.convert("RGB")
    image_tensor = _preprocess(image_rgb).unsqueeze(0).to(_device)
    with torch.no_grad():
        embedding = _model.encode_image(image_tensor)
        embedding = embedding / embedding.norm(dim=-1, keepdim=True)
    return embedding[0].detach().cpu().float().tolist()


@app.post("/v1/embeddings/image", response_model=EmbeddingResponse)
async def embed_image(file: UploadFile = File(...)):
    """Encode an uploaded image file into a normalized CLIP embedding vector."""
    try:
        contents = await file.read()
        image = Image.open(io.BytesIO(contents))
        vec = _encode_pil_image(image)
        return EmbeddingResponse(
            embedding=vec,
            dimensions=len(vec),
            model=MODEL_NAME,
        )
    except Exception as e:
        logger.error(f"Image embedding failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Image embedding failed: {e}")


@app.post("/v1/embeddings/image/bytes", response_model=EmbeddingResponse)
async def embed_image_bytes(request: Request):
    """Encode raw image bytes in request body into a normalized CLIP embedding vector."""
    try:
        contents = await request.body()
        image = Image.open(io.BytesIO(contents))
        vec = _encode_pil_image(image)
        return EmbeddingResponse(
            embedding=vec,
            dimensions=len(vec),
            model=MODEL_NAME,
        )
    except Exception as e:
        logger.error(f"Raw image bytes embedding failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Image bytes embedding failed: {e}")


@app.post("/v1/embeddings/text", response_model=EmbeddingResponse)
async def embed_text(request: TextEmbeddingRequest):
    """Encode a text query into the shared CLIP embedding space."""
    try:
        tokens = _tokenizer([request.text]).to(_device)
        with torch.no_grad():
            embedding = _model.encode_text(tokens)
            embedding = embedding / embedding.norm(dim=-1, keepdim=True)
        vec = embedding[0].detach().cpu().float().tolist()
        return EmbeddingResponse(
            embedding=vec,
            dimensions=len(vec),
            model=MODEL_NAME,
        )
    except Exception as e:
        logger.error(f"Text embedding failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Text embedding failed: {e}")


@app.post("/v1/embeddings/text/batch", response_model=BatchEmbeddingResponse)
async def embed_text_batch(request: TextBatchRequest):
    """Batch encode multiple text strings into the shared CLIP embedding space."""
    try:
        if not request.texts:
            return BatchEmbeddingResponse(embeddings=[], dimensions=EMBEDDING_DIM, model=MODEL_NAME)
        tokens = _tokenizer(request.texts).to(_device)
        with torch.no_grad():
            embeddings = _model.encode_text(tokens)
            embeddings = embeddings / embeddings.norm(dim=-1, keepdim=True)
        vecs = embeddings.detach().cpu().float().tolist()
        return BatchEmbeddingResponse(
            embeddings=vecs,
            dimensions=EMBEDDING_DIM,
            model=MODEL_NAME,
        )
    except Exception as e:
        logger.error(f"Batch text embedding failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Batch text embedding failed: {e}")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model": MODEL_NAME,
        "pretrained": PRETRAINED,
        "device": str(_device),
        "dimensions": EMBEDDING_DIM,
    }
