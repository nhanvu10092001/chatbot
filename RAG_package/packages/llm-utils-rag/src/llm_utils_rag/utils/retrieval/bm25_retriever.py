"""BM25 sparse retriever for hybrid search.

Uses rank_bm25 for keyword-based retrieval as the sparse component
in a hybrid (sparse + dense) retrieval pipeline.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from langchain_core.callbacks import (
    AsyncCallbackManagerForRetrieverRun,
    CallbackManagerForRetrieverRun,
)
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

logger = logging.getLogger(__name__)


def _tokenize(text: str) -> List[str]:
    """Simple whitespace + punctuation tokenizer with lowercasing."""
    text = text.lower()
    tokens = re.findall(r"\b\w+\b", text)
    return tokens


class BM25Retriever(BaseRetriever):
    """BM25 keyword retriever backed by rank_bm25.

    Builds an in-memory BM25 index from a list of LangChain Documents.
    Designed to be used alongside a dense vector retriever for hybrid search.

    Usage:
        docs = vectorstore.similarity_search("", k=10000)  # all docs
        retriever = BM25Retriever.from_documents(docs, k=5)
        results = retriever.invoke("exact keyword query")
    """

    documents: List[Document] = []
    k: int = 5
    bm25_params: Dict[str, float] = {"k1": 1.5, "b": 0.75}

    # Private attrs — not serialized
    _index: Any = None
    _tokenized_corpus: List[List[str]] = []

    class Config:
        arbitrary_types_allowed = True

    @classmethod
    def from_documents(
        cls,
        documents: List[Document],
        k: int = 5,
        bm25_params: Optional[Dict[str, float]] = None,
    ) -> "BM25Retriever":
        """Build a BM25 index from a list of documents."""
        instance = cls(
            documents=documents,
            k=k,
            bm25_params=bm25_params or {"k1": 1.5, "b": 0.75},
        )
        instance._build_index()
        return instance

    @staticmethod
    def _apply_metadata_filter(
        docs: List[Document], active_filter: Dict[str, Any]
    ) -> List[Document]:
        """Filter documents in memory according to active_filter."""
        if not active_filter or not docs:
            return docs

        def _matches_filter(d_meta: dict, fk: str, fv: Any) -> bool:
            val = d_meta.get(fk)
            if val is None and fk in ("filename", "file_id"):
                val = d_meta.get("unique_filename")
            if isinstance(fv, dict) and "$in" in fv:
                allowed = set(fv["$in"])
                return (
                    val in allowed
                    or d_meta.get("unique_filename") in allowed
                    or d_meta.get("filename") in allowed
                )
            if isinstance(fv, (list, tuple, set)):
                allowed = set(fv)
                return val in allowed or d_meta.get("unique_filename") in allowed
            return (
                val == fv
                or (fk in ("filename", "file_id") and d_meta.get("unique_filename") == fv)
            )

        return [
            d
            for d in docs
            if all(
                _matches_filter(d.metadata or {}, fk, fv)
                for fk, fv in active_filter.items()
            )
        ]

    @classmethod
    def from_vectorstore(
        cls,
        vectorstore: Any,
        k: int = 5,
        fetch_k: int = 10000,
        bm25_params: Optional[Dict[str, float]] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
    ) -> "BM25Retriever":
        """Build BM25 index synchronously by fetching docs from a sync vectorstore."""
        active_filter = {
            k_f: v_f for k_f, v_f in (metadata_filter or {}).items() if v_f is not None
        }
        docs: List[Document] = []

        # Avoid calling sync similarity_search if vectorstore is in async_mode
        if getattr(vectorstore, "async_mode", False):
            logger.warning(
                "BM25Retriever.from_vectorstore called on async_mode vectorstore; "
                "use await BM25Retriever.afrom_vectorstore() instead."
            )
            return cls.from_documents([], k=k, bm25_params=bm25_params)

        try:
            if active_filter:
                docs = vectorstore.similarity_search("", k=fetch_k, filter=active_filter)
            else:
                docs = vectorstore.similarity_search("", k=fetch_k)
        except Exception:
            logger.debug("similarity_search('') failed, trying fallback fetch")
            if hasattr(vectorstore, "_make_sync_session"):
                try:
                    from sqlalchemy import text as sql_text

                    coll_name = getattr(vectorstore, "collection_name", "documents")
                    with vectorstore._make_sync_session() as session:
                        rows = session.execute(
                            sql_text(
                                """
                                SELECT e.document, e.cmetadata
                                FROM langchain_pg_embedding e
                                JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                                WHERE c.name = :coll_name
                                LIMIT :fetch_k
                                """
                            ),
                            {"coll_name": coll_name, "fetch_k": fetch_k},
                        ).fetchall()
                        docs = [
                            Document(
                                page_content=r[0] or "",
                                metadata=r[1] if isinstance(r[1], dict) else {},
                            )
                            for r in rows
                        ]
                except Exception as pg_err:
                    logger.error("Failed to fetch docs from sync PGVector session: %s", pg_err)
                    docs = []
            elif hasattr(vectorstore, "get"):
                try:
                    result = vectorstore.get()
                    docs = [
                        Document(page_content=text, metadata=meta)
                        for text, meta in zip(
                            result.get("documents", []),
                            result.get("metadatas", [{}] * len(result.get("documents", []))),
                        )
                    ]
                except Exception as e:
                    logger.error("Failed to fetch docs from vectorstore.get(): %s", e)
                    docs = []

        docs = cls._apply_metadata_filter(docs, active_filter)
        logger.info("BM25 (sync): indexed %d documents from vectorstore", len(docs))
        return cls.from_documents(docs, k=k, bm25_params=bm25_params)

    @classmethod
    async def afrom_vectorstore(
        cls,
        vectorstore: Any,
        k: int = 5,
        fetch_k: int = 10000,
        bm25_params: Optional[Dict[str, float]] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
    ) -> "BM25Retriever":
        """Build BM25 index asynchronously by fetching docs from an async or sync vectorstore."""
        active_filter = {
            k_f: v_f for k_f, v_f in (metadata_filter or {}).items() if v_f is not None
        }
        docs: List[Document] = []

        # 1. Fast path for async PGVector: query documents directly via _make_async_session
        # without making an extra embedding HTTP request for an empty string "".
        if hasattr(vectorstore, "_make_async_session") and getattr(vectorstore, "async_mode", False):
            try:
                from sqlalchemy import text as sql_text

                if hasattr(vectorstore, "__apost_init__"):
                    await vectorstore.__apost_init__()
                coll_name = getattr(vectorstore, "collection_name", "documents")
                async with vectorstore._make_async_session() as session:
                    res = await session.execute(
                        sql_text(
                            """
                            SELECT e.document, e.cmetadata
                            FROM langchain_pg_embedding e
                            JOIN langchain_pg_collection c ON e.collection_id = c.uuid
                            WHERE c.name = :coll_name
                            LIMIT :fetch_k
                            """
                        ),
                        {"coll_name": coll_name, "fetch_k": fetch_k},
                    )
                    rows = res.fetchall()
                    docs = [
                        Document(
                            page_content=r[0] or "",
                            metadata=r[1] if isinstance(r[1], dict) else {},
                        )
                        for r in rows
                    ]
            except Exception as pg_err:
                logger.debug(
                    "Direct async PGVector session fetch failed (%s), falling back to asimilarity_search",
                    pg_err,
                )
                docs = []

        # 2. Fallback to asimilarity_search if docs not yet loaded
        if not docs and hasattr(vectorstore, "asimilarity_search"):
            try:
                if active_filter:
                    docs = await vectorstore.asimilarity_search("", k=fetch_k, filter=active_filter)
                else:
                    docs = await vectorstore.asimilarity_search("", k=fetch_k)
            except Exception as e:
                logger.warning("Async asimilarity_search('') failed: %s", e)
                docs = []
        elif not docs and not getattr(vectorstore, "async_mode", False):
            return cls.from_vectorstore(
                vectorstore,
                k=k,
                fetch_k=fetch_k,
                bm25_params=bm25_params,
                metadata_filter=metadata_filter,
            )

        docs = cls._apply_metadata_filter(docs, active_filter)
        logger.info("BM25 (async): indexed %d documents from vectorstore", len(docs))
        return cls.from_documents(docs, k=k, bm25_params=bm25_params)

    def _build_index(self):
        """Build the BM25 index from stored documents using Lucene-style non-negative IDF."""
        import math
        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            raise ImportError(
                "rank_bm25 is required for BM25 retrieval. "
                "Install with: pip install rank-bm25"
            )

        self._tokenized_corpus = [_tokenize(doc.page_content) for doc in self.documents]
        if not self._tokenized_corpus:
            self._index = None
            return

        self._index = BM25Okapi(
            self._tokenized_corpus,
            k1=self.bm25_params.get("k1", 1.5),
            b=self.bm25_params.get("b", 0.75),
        )
        # Apply Lucene BM25 non-negative IDF: ln(1 + (N - df + 0.5) / (df + 0.5))
        # Prevents zero/negative scores on small corpora or single-document filtered searches
        n_docs = self._index.corpus_size
        doc_freqs: Dict[str, int] = {}
        for tokens in self._tokenized_corpus:
            for token in set(tokens):
                doc_freqs[token] = doc_freqs.get(token, 0) + 1
        for word, freq in doc_freqs.items():
            self._index.idf[word] = math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))

        logger.info("BM25 index built: %d documents", len(self.documents))

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[CallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        """Retrieve documents matching the query using BM25."""
        if self._index is None:
            self._build_index()

        if not self.documents:
            return []

        tokenized_query = _tokenize(query)
        scores = self._index.get_scores(tokenized_query)

        # Pair docs with scores, sort descending
        scored = sorted(
            zip(self.documents, scores),
            key=lambda x: x[1],
            reverse=True,
        )

        results = []
        for doc, score in scored[: self.k]:
            if score > 0:
                # Attach BM25 score to metadata
                doc_copy = Document(
                    page_content=doc.page_content,
                    metadata={**doc.metadata, "bm25_score": float(score)},
                )
                results.append(doc_copy)

        logger.debug("BM25 returned %d docs for query: %s", len(results), query[:50])
        return results

    async def _aget_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[AsyncCallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        """Asynchronously retrieve documents matching the query using BM25."""
        return self._get_relevant_documents(query)
