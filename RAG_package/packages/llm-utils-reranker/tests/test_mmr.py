import numpy as np
import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from llm_utils_reranker.mmr import compute_mmr, apply_mmr_to_documents


class MockEmbeddings(Embeddings):
    """Deterministic mock embeddings for testing."""

    def __init__(self, mapping: dict[str, list[float]]):
        self.mapping = mapping

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.mapping.get(t, [0.0, 0.0, 1.0]) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]


def test_compute_mmr_penalizes_redundant_documents():
    """Verify that MMR prefers diverse documents over redundant high-score documents."""
    # Doc 0: Topic A (high score)
    # Doc 1: Topic A duplicate (slightly lower score, but high similarity to Doc 0)
    # Doc 2: Topic B (moderate score, orthogonal to Topic A)
    # Doc 3: Topic C (lower score, orthogonal)
    doc_vectors = np.array([
        [1.0, 0.0, 0.0],       # Doc 0
        [0.99, 0.01, 0.0],     # Doc 1: almost identical to Doc 0
        [0.0, 1.0, 0.0],       # Doc 2: diverse from Doc 0
        [0.0, 0.0, 1.0],       # Doc 3: diverse
    ])
    # Normalize vectors
    norms = np.linalg.norm(doc_vectors, axis=1, keepdims=True)
    doc_vectors = doc_vectors / norms

    relevance_scores = [0.95, 0.93, 0.80, 0.60]

    # Without MMR (pure score): Top 2 would be [0, 1] (redundant!)
    # With MMR (lambda=0.5):
    # Step 1: picks Doc 0 (highest score)
    # Step 2:
    #   Doc 1 score: 0.5 * 0.93 - 0.5 * 0.99 = 0.465 - 0.495 = -0.03
    #   Doc 2 score: 0.5 * 0.80 - 0.5 * 0.00 = 0.40
    #   Doc 3 score: 0.5 * 0.60 - 0.5 * 0.00 = 0.30
    # -> MMR must pick Doc 2 instead of Doc 1!
    selected_indices = compute_mmr(
        doc_embeddings=doc_vectors,
        relevance_scores=relevance_scores,
        top_k=2,
        lambda_mult=0.5,
    )

    assert selected_indices == [0, 2], f"Expected [0, 2], got {selected_indices}"


def test_apply_mmr_to_documents_with_embeddings():
    docs = [
        Document(page_content="PostgreSQL pgvector installation", metadata={"rerank_score": 0.95}),
        Document(page_content="PostgreSQL pgvector setup guide", metadata={"rerank_score": 0.94}),
        Document(page_content="MinIO S3 object storage setup", metadata={"rerank_score": 0.85}),
        Document(page_content="FastAPI websocket streaming", metadata={"rerank_score": 0.70}),
    ]

    mock_embeddings = MockEmbeddings({
        "PostgreSQL pgvector installation": [1.0, 0.0, 0.0],
        "PostgreSQL pgvector setup guide": [0.99, 0.02, 0.0],
        "MinIO S3 object storage setup": [0.0, 1.0, 0.0],
        "FastAPI websocket streaming": [0.0, 0.0, 1.0],
    })

    reranked = apply_mmr_to_documents(
        documents=docs,
        embeddings=mock_embeddings,
        top_k=2,
        lambda_mult=0.5,
    )

    assert len(reranked) == 2
    assert reranked[0].page_content == "PostgreSQL pgvector installation"
    assert reranked[1].page_content == "MinIO S3 object storage setup"
    assert "mmr_score" in reranked[0].metadata
    assert "mmr_rank" in reranked[0].metadata
    assert reranked[0].metadata["mmr_rank"] == 1
    assert reranked[1].metadata["mmr_rank"] == 2


def test_reranker_factory_with_mmr():
    from llm_utils_reranker import RerankerFactory

    config = {
        "reranking": {
            "enabled": True,
            "provider": "flashrank",
            "top_k": 5,
            "mmr": {
                "enabled": True,
                "lambda_mult": 0.65,
            },
        }
    }
    mock_embeddings = MockEmbeddings({})
    reranker = RerankerFactory.create_reranker(config, embeddings=mock_embeddings)

    assert reranker is not None
    assert reranker.mmr_enabled is True
    assert reranker.mmr_lambda == 0.65
    assert reranker.embeddings is mock_embeddings
