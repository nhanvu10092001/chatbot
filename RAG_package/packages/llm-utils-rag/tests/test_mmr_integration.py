import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from llm_utils_reranker import RerankerFactory
from llm_utils_reranker.mmr import compute_mmr, apply_mmr_to_documents


class DummyEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # Map text to simple orthogonal / parallel vectors
        vecs = []
        for t in texts:
            if "alpha" in t:
                vecs.append([1.0, 0.0, 0.0])
            elif "beta" in t:
                vecs.append([0.0, 1.0, 0.0])
            elif "gamma" in t:
                vecs.append([0.0, 0.0, 1.0])
            else:
                vecs.append([0.5, 0.5, 0.0])
        return vecs

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]


def test_mmr_integration_with_cross_encoder_mock():
    # Candidates:
    # 2 docs on "alpha" with high scores (0.95 and 0.93)
    # 1 doc on "beta" with score 0.85
    # 1 doc on "gamma" with score 0.75
    docs = [
        Document(page_content="alpha doc 1", metadata={"rerank_score": 0.95}),
        Document(page_content="alpha doc 2 duplicate", metadata={"rerank_score": 0.93}),
        Document(page_content="beta doc distinct", metadata={"rerank_score": 0.85}),
        Document(page_content="gamma doc distinct", metadata={"rerank_score": 0.75}),
    ]

    embeddings = DummyEmbeddings()
    selected = apply_mmr_to_documents(
        documents=docs,
        embeddings=embeddings,
        top_k=2,
        lambda_mult=0.5,
    )

    assert len(selected) == 2
    assert selected[0].page_content == "alpha doc 1"
    # The duplicate alpha doc should be skipped due to MMR penalty in favor of beta
    assert selected[1].page_content == "beta doc distinct"
