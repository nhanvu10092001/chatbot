"""Maximal Marginal Relevance (MMR) implementation for post-reranking diversity."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, List, Optional, Sequence

import numpy as np
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

logger = logging.getLogger(__name__)


def compute_mmr(
    doc_embeddings: np.ndarray,
    relevance_scores: Sequence[float],
    top_k: int = 5,
    lambda_mult: float = 0.5,
) -> List[int]:
    """Compute document indices using Maximal Marginal Relevance (MMR).

    MMR balances relevance to the query with diversity among the selected documents:
        MMR = argmax_{d_i in D \\ S} [ lambda * Sim_1(d_i, q) - (1 - lambda) * max_{d_j in S} Sim_2(d_i, d_j) ]

    Args:
        doc_embeddings: 2D numpy array of shape (N, D) representing document vectors.
        relevance_scores: Sequence of relevance scores for each document (e.g. from Cross-Encoder).
        top_k: Number of diverse documents to select.
        lambda_mult: Trade-off parameter between 0 and 1.
                     1.0 = pure relevance (no diversity penalty).
                     0.0 = maximal diversity.
                     0.5-0.7 = standard balanced threshold.

    Returns:
        List of selected document indices in selection order.
    """
    n_docs = len(relevance_scores)
    if n_docs == 0:
        return []
    if n_docs <= top_k:
        # If fewer documents than top_k, sort by relevance score descending
        return list(np.argsort(relevance_scores)[::-1])

    # Convert embeddings to float32 numpy array
    embeddings = np.array(doc_embeddings, dtype=np.float32)
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    # Avoid division by zero
    norms = np.where(norms == 0, 1.0, norms)
    normalized_embeddings = embeddings / norms

    # Normalize relevance scores to [0, 1] range for balanced weighting with cosine similarity
    scores = np.array(relevance_scores, dtype=np.float32)
    s_min, s_max = np.min(scores), np.max(scores)
    if s_max > s_min:
        norm_scores = (scores - s_min) / (s_max - s_min)
    else:
        norm_scores = np.ones_like(scores)

    # Compute full pairwise similarity matrix: shape (N, N)
    sim_matrix = np.dot(normalized_embeddings, normalized_embeddings.T)

    selected: List[int] = []
    unselected = list(range(n_docs))

    # Step 1: Pick document with highest relevance score
    best_first = int(np.argmax(norm_scores))
    selected.append(best_first)
    unselected.remove(best_first)

    # Step 2: Iteratively pick remaining documents
    while len(selected) < top_k and unselected:
        best_candidate = -1
        best_mmr_score = -float("inf")

        for candidate in unselected:
            # Maximum similarity between candidate and already selected documents
            max_sim_to_selected = max(sim_matrix[candidate, sel] for sel in selected)
            mmr_score = lambda_mult * norm_scores[candidate] - (1.0 - lambda_mult) * max_sim_to_selected

            if mmr_score > best_mmr_score:
                best_mmr_score = mmr_score
                best_candidate = candidate

        if best_candidate == -1:
            break

        selected.append(best_candidate)
        unselected.remove(best_candidate)

    return selected


def apply_mmr_to_documents(
    documents: List[Document],
    embeddings: Optional[Embeddings] = None,
    top_k: int = 5,
    lambda_mult: float = 0.7,
    relevance_scores: Optional[List[float]] = None,
) -> List[Document]:
    """Applies MMR selection to a list of reranked documents using an embedding model.

    Args:
        documents: Candidate documents (typically scored by Cross-Encoder / FlashRank).
        embeddings: LangChain Embeddings model to compute pairwise document similarity.
        top_k: Number of diverse documents to return.
        lambda_mult: Diversity balancing parameter (0.0 to 1.0).
        relevance_scores: Optional explicit scores. If None, extracted from document metadata.

    Returns:
        List of selected documents with MMR metadata, ordered by selection.
    """
    if not documents:
        return []

    if len(documents) <= 1 or top_k <= 0:
        return documents[:top_k]

    # Resolve scores
    if relevance_scores is None:
        scores = []
        for doc in documents:
            score = (
                doc.metadata.get("rerank_score")
                or doc.metadata.get("hybrid_rrf_score")
                or doc.metadata.get("relevance_score")
                or 1.0
            )
            scores.append(float(score))
    else:
        scores = list(relevance_scores)

    # If no embeddings model provided, fallback to sorting by score
    if embeddings is None:
        logger.debug("No embeddings model provided for MMR; returning top_k by score.")
        return documents[:top_k]

    # Cap candidate pool to top candidates to avoid expensive embedding calculation on large pools
    max_candidates = max(top_k * 3, 15)
    if len(documents) > max_candidates:
        documents = documents[:max_candidates]
        scores = scores[:max_candidates]

    try:
        texts = [doc.page_content for doc in documents]
        doc_vectors = embeddings.embed_documents(texts)
        selected_indices = compute_mmr(
            doc_embeddings=np.array(doc_vectors),
            relevance_scores=scores,
            top_k=top_k,
            lambda_mult=lambda_mult,
        )

        selected_docs: List[Document] = []
        for rank, idx in enumerate(selected_indices, start=1):
            doc = documents[idx]
            doc.metadata["mmr_rank"] = rank
            doc.metadata["mmr_lambda"] = lambda_mult
            doc.metadata["mmr_score"] = float(scores[idx])
            selected_docs.append(doc)

        logger.info(
            f"MMR selected {len(selected_docs)} diverse docs from {len(documents)} candidates "
            f"(lambda={lambda_mult}, top_k={top_k})"
        )
        return selected_docs

    except Exception as e:
        logger.warning(f"MMR execution failed: {e}. Falling back to top_k by score.", exc_info=True)
        return documents[:top_k]


async def aapply_mmr_to_documents(
    documents: List[Document],
    embeddings: Optional[Embeddings] = None,
    top_k: int = 5,
    lambda_mult: float = 0.7,
    relevance_scores: Optional[List[float]] = None,
) -> List[Document]:
    """Asynchronously applies MMR selection to a list of reranked documents using an embedding model."""
    if not documents:
        return []

    if len(documents) <= 1 or top_k <= 0:
        return documents[:top_k]

    if relevance_scores is None:
        scores = []
        for doc in documents:
            score = (
                doc.metadata.get("rerank_score")
                or doc.metadata.get("hybrid_rrf_score")
                or doc.metadata.get("relevance_score")
                or 1.0
            )
            scores.append(float(score))
    else:
        scores = list(relevance_scores)

    if embeddings is None:
        logger.debug("No embeddings model provided for MMR; returning top_k by score.")
        return documents[:top_k]

    # Cap candidate pool to top candidates to avoid expensive embedding calculation on large pools
    max_candidates = max(top_k * 3, 15)
    if len(documents) > max_candidates:
        documents = documents[:max_candidates]
        scores = scores[:max_candidates]

    try:
        texts = [doc.page_content for doc in documents]
        if hasattr(embeddings, "aembed_documents"):
            doc_vectors = await embeddings.aembed_documents(texts)
        else:
            doc_vectors = await asyncio.to_thread(embeddings.embed_documents, texts)

        selected_indices = compute_mmr(
            doc_embeddings=np.array(doc_vectors),
            relevance_scores=scores,
            top_k=top_k,
            lambda_mult=lambda_mult,
        )

        selected_docs: List[Document] = []
        for rank, idx in enumerate(selected_indices, start=1):
            doc = documents[idx]
            doc.metadata["mmr_rank"] = rank
            doc.metadata["mmr_lambda"] = lambda_mult
            doc.metadata["mmr_score"] = float(scores[idx])
            selected_docs.append(doc)

        logger.info(
            f"MMR (async) selected {len(selected_docs)} diverse docs from {len(documents)} candidates "
            f"(lambda={lambda_mult}, top_k={top_k})"
        )
        return selected_docs

    except Exception as e:
        logger.warning(f"Async MMR execution failed: {e}. Falling back to top_k by score.", exc_info=True)
        return documents[:top_k]
