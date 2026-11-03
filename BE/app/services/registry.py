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


@dataclass
class ServiceBundle:
    llm: object
    embeddings: object
    rag_plugin: object
    indexing_service: object
    query_service: object
    deletion_service: object
    reranker: object
    rag_config: dict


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
    from llm_utils_rag import RAGPlugin, IndexingService, QueryService, DeletionService
    from llm_utils_reranker import RerankerFactory

    rag_cfg = settings.get_rag_config()

    llm = create_llm(rag_cfg["llm"])
    embeddings = EmbeddingsFactory.create_embeddings(rag_cfg["embeddings"])
    reranker = RerankerFactory.create_reranker(rag_cfg, llm=llm)

    logger.info("Initializing RAG Plugin and Services...")
    rag_plugin = RAGPlugin(rag_cfg)
    indexing_service = IndexingService(rag_cfg)
    query_service = QueryService(rag_cfg)
    deletion_service = DeletionService(rag_cfg)

    logger.info("All RAG services initialized.")

    return ServiceBundle(
        llm=llm,
        embeddings=embeddings,
        rag_plugin=rag_plugin,
        indexing_service=indexing_service,
        query_service=query_service,
        deletion_service=deletion_service,
        reranker=reranker,
        rag_config=rag_cfg,
    )
