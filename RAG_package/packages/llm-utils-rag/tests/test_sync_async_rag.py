"""Unit tests verifying sync vs async isolation across RAG retrieval and reranking/MMR."""

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from llm_utils_rag.factories.retriever_factory import RetrieverFactory
from llm_utils_rag.utils.retrieval.bm25_retriever import BM25Retriever
from llm_utils_reranker.mmr import aapply_mmr_to_documents


class AsyncOnlyEmbeddings(Embeddings):
    """Embeddings mock that fails if sync embed_documents is called inside an async path."""

    def __init__(self):
        self.async_called = False

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise AssertionError("Sync embed_documents() must not be called in async MMR path!")

    def embed_query(self, text: str) -> list[float]:
        raise AssertionError("Sync embed_query() must not be called in async path!")

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        self.async_called = True
        vecs = []
        for t in texts:
            if "alpha" in t:
                vecs.append([1.0, 0.0, 0.0])
            elif "beta" in t:
                vecs.append([0.0, 1.0, 0.0])
            else:
                vecs.append([0.0, 0.0, 1.0])
        return vecs

    async def aembed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]


class AsyncModeMockVectorStore:
    """Simulates langchain_postgres.PGVector with async_mode=True."""

    async_mode = True

    def similarity_search(self, query: str, k: int = 4, filter=None, **kwargs):
        raise AssertionError("This method must be called without async_mode")

    async def asimilarity_search(self, query: str, k: int = 4, filter=None, **kwargs):
        return [
            Document(page_content="Async PGVector document 1", metadata={"file_id": "fid-1"}),
            Document(page_content="Async PGVector document 2", metadata={"file_id": "fid-2"}),
        ]

    def as_retriever(self, **kwargs):
        from langchain_core.retrievers import BaseRetriever

        class DummyRetriever(BaseRetriever):
            def _get_relevant_documents(self, query: str, *, run_manager=None):
                return []

            async def _aget_relevant_documents(self, query: str, *, run_manager=None):
                return [
                    Document(page_content="Async PGVector document 1", metadata={"file_id": "fid-1"})
                ]

        return DummyRetriever()


@pytest.mark.asyncio
async def test_bm25_afrom_vectorstore_and_hybrid_acreate_do_not_call_sync_on_async_vectorstore():
    vs = AsyncModeMockVectorStore()

    # 1. Direct BM25Retriever.afrom_vectorstore
    bm25 = await BM25Retriever.afrom_vectorstore(vs, k=5)
    assert len(bm25.documents) == 2
    res = await bm25.ainvoke("Async PGVector")
    assert len(res) >= 1

    # 2. RetrieverFactory.acreate_retriever with hybrid provider
    hybrid = await RetrieverFactory.acreate_retriever(
        config={"provider": "hybrid", "hybrid": {"k": 5, "bm25_k": 5}},
        vectorstore=vs,
        llm=None,
        metadata={"file_id": "fid-1"},
    )
    hybrid_docs = await hybrid.ainvoke("Async PGVector document 1")
    assert len(hybrid_docs) == 1
    assert hybrid_docs[0].metadata["file_id"] == "fid-1"


@pytest.mark.asyncio
async def test_aapply_mmr_uses_aembed_documents():
    docs = [
        Document(page_content="alpha topic 1", metadata={"rerank_score": 0.95}),
        Document(page_content="alpha topic 2 duplicate", metadata={"rerank_score": 0.93}),
        Document(page_content="beta topic distinct", metadata={"rerank_score": 0.85}),
    ]
    emb = AsyncOnlyEmbeddings()
    selected = await aapply_mmr_to_documents(
        documents=docs,
        embeddings=emb,
        top_k=2,
        lambda_mult=0.5,
    )
    assert emb.async_called is True
    assert len(selected) == 2
    assert selected[0].page_content == "alpha topic 1"
    assert selected[1].page_content == "beta topic distinct"
