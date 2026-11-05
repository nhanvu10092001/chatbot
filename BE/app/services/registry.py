"""Lazy singleton registry for RAG services.

All services are initialized on first access, not at import time.
Thread-safe via threading.Lock.
"""

import logging
import threading
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_instance: Optional["ServiceBundle"] = None


class ServiceBundle:
    """Lazy service bundle so the API process only loads heavy RAG/Reranker components if accessed directly."""

    def __init__(
        self,
        llm: object,
        embeddings: object,
        rag_config: dict,
        rag_plugin: Optional[object] = None,
        indexing_service: Optional[object] = None,
        query_service: Optional[object] = None,
        deletion_service: Optional[object] = None,
        reranker: Optional[object] = None,
    ):
        self.llm = llm
        self.embeddings = embeddings
        self.rag_config = rag_config
        self._rag_plugin = rag_plugin
        self._indexing_service = indexing_service
        self._query_service = query_service
        self._deletion_service = deletion_service
        self._reranker = reranker
        self._lazy_lock = threading.Lock()

    @property
    def rag_plugin(self) -> object:
        if self._rag_plugin is None:
            with self._lazy_lock:
                if self._rag_plugin is None:
                    from llm_utils_rag import RAGPlugin

                    self._rag_plugin = RAGPlugin(self.rag_config)
        return self._rag_plugin

    @rag_plugin.setter
    def rag_plugin(self, value: object) -> None:
        self._rag_plugin = value

    @property
    def indexing_service(self) -> object:
        if self._indexing_service is None:
            with self._lazy_lock:
                if self._indexing_service is None:
                    from llm_utils_rag import IndexingService

                    self._indexing_service = IndexingService(self.rag_config)
        return self._indexing_service

    @indexing_service.setter
    def indexing_service(self, value: object) -> None:
        self._indexing_service = value

    @property
    def query_service(self) -> object:
        if self._query_service is None:
            with self._lazy_lock:
                if self._query_service is None:
                    from llm_utils_rag import QueryService

                    self._query_service = QueryService(self.rag_config)
        return self._query_service

    @query_service.setter
    def query_service(self, value: object) -> None:
        self._query_service = value

    @property
    def deletion_service(self) -> object:
        if self._deletion_service is None:
            with self._lazy_lock:
                if self._deletion_service is None:
                    from llm_utils_rag import DeletionService

                    self._deletion_service = DeletionService(self.rag_config)
        return self._deletion_service

    @deletion_service.setter
    def deletion_service(self, value: object) -> None:
        self._deletion_service = value

    @property
    def reranker(self) -> object:
        if self._reranker is None:
            with self._lazy_lock:
                if self._reranker is None:
                    from llm_utils_reranker import RerankerFactory

                    self._reranker = RerankerFactory.create_reranker(self.rag_config, llm=self.llm)
        return self._reranker

    @reranker.setter
    def reranker(self, value: object) -> None:
        self._reranker = value


def get_services() -> ServiceBundle:
    global _instance
    if _instance is not None:
        return _instance
    with _lock:
        if _instance is not None:
            return _instance
        _instance = _initialize_services()
        return _instance


def _initialize_services() -> ServiceBundle:
    from app.config import settings
    from app.agent.llm import create_llm
    from llm_utils_llm import EmbeddingsFactory

    rag_cfg = settings.get_rag_config()

    llm = create_llm(rag_cfg["llm"])
    embeddings = EmbeddingsFactory.create_embeddings(rag_cfg["embeddings"])

    logger.info("Core LLM & Embeddings initialized (RAG/Reranker services are lazy-loaded on demand).")

    return ServiceBundle(
        llm=llm,
        embeddings=embeddings,
        rag_config=rag_cfg,
    )
