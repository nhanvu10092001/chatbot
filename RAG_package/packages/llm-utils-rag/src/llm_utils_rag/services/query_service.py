"""Query service — handles RAG retrieval and answer generation.

Extracts the sync/async query logic from RAGPlugin into a focused service
with shared retriever-building and response-parsing logic.
"""

import asyncio
import logging
import time
from typing import Any, Dict, List

from langchain_core.language_models import BaseLanguageModel
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from llm_utils_llm import EmbeddingsFactory, LLMFactory
from llm_utils_vector import VectorStoreManager as VectorStoreFactory

from ..utils.chunking.structure import LOCATOR_KEYS, format_locator
from ..factories import RetrieverFactory, RerankerFactory
from ..utils.retrieval import create_semantic_rag_chain
from ..utils.retrieval.query_transforms import QueryTransformPipeline
from ..utils.retrieval.adaptive_rag import AdaptiveRAGPipeline

logger = logging.getLogger(__name__)


class QueryService:
    """Handles document querying through the RAG pipeline."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._cached_reranker = None
        self._reranker_initialized = False

    # ── Shared helpers ─────────────────────────────────────────────────

    def _validate_query_context(self, context: Dict[str, Any]):
        query = context.get("query")
        if not query:
            raise ValueError("query is required")
        default_coll = "documents"
        collection_name = context.get("collection_name") or default_coll
        return query, collection_name

    def _get_vector_provider(self, context: Dict[str, Any]) -> str:
        return context.get("vector_provider") or self.config.get(
            "vector_store", {}
        ).get("provider", "qdrant")

    def _build_metadata_filter(self, context: Dict[str, Any]) -> dict:
        filter_dict = {}
        file_ids = context.get("file_ids")
        file_id = context.get("file_id")
        fn = context.get("filename")

        if file_ids and isinstance(file_ids, (list, tuple, set)):
            clean_ids = [str(fid).strip() for fid in file_ids if fid and str(fid).strip()]
            if len(clean_ids) == 1:
                filter_dict["file_id"] = clean_ids[0]
            elif len(clean_ids) > 1:
                filter_dict["file_id"] = {"$in": clean_ids}
        elif file_id and str(file_id).strip():
            filter_dict["file_id"] = str(file_id).strip()
        elif fn is not None and str(fn).strip():
            filter_dict["filename"] = str(fn).strip()
        return filter_dict

    def _build_retriever(self, context, vectorstore, llm):
        """Build a (possibly combined) retriever from vs_id list."""
        retriever_config = self.config.get(
            "retriever", {"provider": "vector_store_retriever"}
        )
        metadata_filter = self._build_metadata_filter(context)
        combined = []
        vs_id_list = context.get("vs_id", [])

        if not vs_id_list:
            metadata = {**metadata_filter}
            retriever = RetrieverFactory.create_retriever(
                config=retriever_config,
                vectorstore=vectorstore,
                llm=llm,
                metadata=metadata,
            )
            combined.append(retriever)
        else:
            for vs_id_metadata in vs_id_list:
                metadata = {**metadata_filter}
                if vs_id_metadata and vs_id_metadata.strip():
                    metadata["vs_id"] = vs_id_metadata
                retriever = RetrieverFactory.create_retriever(
                    config=retriever_config,
                    vectorstore=vectorstore,
                    llm=llm,
                    metadata=metadata,
                )
                combined.append(retriever)

        if len(combined) > 1:
            return RetrieverFactory.combined_retriever(combined)
        return combined[0]

    async def _build_retriever_async(self, context, vectorstore, llm):
        """Asynchronously build a (possibly combined) retriever from vs_id list."""
        retriever_config = self.config.get(
            "retriever", {"provider": "vector_store_retriever"}
        )
        metadata_filter = self._build_metadata_filter(context)
        combined = []
        vs_id_list = context.get("vs_id", [])

        if not vs_id_list:
            metadata = {**metadata_filter}
            retriever = await RetrieverFactory.acreate_retriever(
                config=retriever_config,
                vectorstore=vectorstore,
                llm=llm,
                metadata=metadata,
            )
            combined.append(retriever)
        else:
            for vs_id_metadata in vs_id_list:
                metadata = {**metadata_filter}
                if vs_id_metadata and vs_id_metadata.strip():
                    metadata["vs_id"] = vs_id_metadata
                retriever = await RetrieverFactory.acreate_retriever(
                    config=retriever_config,
                    vectorstore=vectorstore,
                    llm=llm,
                    metadata=metadata,
                )
                combined.append(retriever)

        if len(combined) > 1:
            return RetrieverFactory.combined_retriever(combined)
        return combined[0]

    def _build_reranker(self, llm, embeddings=None):
        """Build or return cached reranker from config (or None if disabled)."""
        if self._reranker_initialized:
            if self._cached_reranker is not None and embeddings is not None:
                self._cached_reranker.embeddings = embeddings
            if self._cached_reranker is not None and llm is not None and hasattr(self._cached_reranker, "llm"):
                self._cached_reranker.llm = llm
            return self._cached_reranker
        if embeddings is None:
            try:
                embeddings_config = self.config.get("embeddings", {})
                embeddings = EmbeddingsFactory.create_embeddings(embeddings_config)
            except Exception as e:
                logger.debug("Could not initialize embeddings for reranker MMR: %s", e)
                embeddings = None
        self._cached_reranker = RerankerFactory.create(self.config, llm=llm, embeddings=embeddings)
        self._reranker_initialized = True
        return self._cached_reranker

    def _create_rag_chain(
        self,
        retriever,
        llm: BaseLanguageModel,
        context: Dict[str, Any] | None = None,
    ):
        """Create a 5-stage SOTA RAG chain (Query Transform → Hybrid Retrieve → Rerank → Adaptive CRAG → Parent Expand)."""
        context = context or {}
        rag_config = self.config.get("retrieval", {})
        use_semantic = rag_config.get("use_semantic_chain", False)
        embeddings = context.get("embeddings")
        reranker = self._build_reranker(llm, embeddings=embeddings)
        rerank_top_k = int(
            context.get("top_k")
            or self.config.get("reranking", {}).get("top_k", 5)
        )
        transform_pipeline = self._build_query_transform_pipeline(llm)
        adaptive_pipeline = self._build_adaptive_pipeline(
            retriever, llm, reranker=reranker, rerank_top_k=rerank_top_k
        )

        if use_semantic:
            chain = create_semantic_rag_chain(
                retriever=retriever,
                llm=llm,
                enable_category_aware_prompts=rag_config.get(
                    "enable_category_prompts", True
                ),
                enable_context_enhancement=rag_config.get(
                    "enable_context_enhancement", True
                ),
                enable_llm_generation=rag_config.get(
                    "enable_llm_generation", False
                ),
            )
            return chain.create_chain()

        def format_docs(docs):
            return "\n\n".join(doc.page_content for doc in docs)

        async def retrieve_and_rerank_async(question: str):
            """Execute the multi-stage retrieval pipeline asynchronously."""
            chat_history = context.get("chat_history", [])
            query_variants = [question]

            # Stage 1: Pre-Retrieval Query Transformation
            if transform_pipeline is not None:
                try:
                    query_variants = await transform_pipeline.transform(
                        question, chat_history=chat_history
                    )
                except Exception as e:
                    logger.warning("QueryTransformPipeline failed: %s", e)
                    query_variants = [question]

            # Stage 2, 3 & 4: Adaptive CRAG Loop OR Multi-Variant Hybrid Retrieve + Rerank
            if adaptive_pipeline is not None:
                adaptive_res = await adaptive_pipeline.retrieve(
                    question, k=rerank_top_k
                )
                docs = adaptive_res.get("documents", [])
                adaptive_meta = adaptive_res.get("metadata", {})
                for d in docs:
                    d.metadata["adaptive_retries"] = adaptive_res.get("retries", 0)
                    d.metadata["final_query"] = adaptive_meta.get("final_query", question)
            else:
                if len(query_variants) > 1:
                    variant_results = await asyncio.gather(
                        *(retriever.ainvoke(v) for v in query_variants),
                        return_exceptions=True,
                    )
                    deduped = {}
                    for res_list in variant_results:
                        if isinstance(res_list, Exception) or not res_list:
                            continue
                        for d in res_list:
                            h = hash(d.page_content.strip())
                            if h not in deduped:
                                d.metadata["query_variants_count"] = len(query_variants)
                                deduped[h] = d
                    docs = list(deduped.values())
                else:
                    docs = await retriever.ainvoke(question)

                # Stage 3: Second-Stage Cross-Encoder / LLM Reranking
                if reranker and docs:
                    docs = await reranker.rerank(question, docs, top_k=rerank_top_k)
                elif docs:
                    docs = docs[:rerank_top_k]

            # Stage 5: Post-Retrieval Parent-Child Expansion (Small-to-Big)
            docs = self._expand_parent_chunks(docs)
            return docs

        def retrieve_and_rerank_sync(payload: Dict[str, Any]) -> Dict[str, Any]:
            question = payload["question"]
            docs = retriever.invoke(question)
            if reranker and docs:
                docs = reranker.rerank_sync(question, docs, top_k=rerank_top_k)
            elif docs:
                docs = docs[:rerank_top_k]
            docs = self._expand_parent_chunks(docs)

            return {
                "context": format_docs(docs),
                "question": question,
                "docs": docs,
            }

        async def retrieve_and_rerank_step_async(payload: Dict[str, Any]) -> Dict[str, Any]:
            question = payload["question"]
            docs = await retrieve_and_rerank_async(question)
            return {
                "context": format_docs(docs),
                "question": question,
                "docs": docs,
            }

        return RunnableLambda(
            func=retrieve_and_rerank_sync,
            afunc=retrieve_and_rerank_step_async,
        )

    def _build_query_transform_pipeline(self, llm):
        """Build query transform pipeline from config (or None if disabled)."""
        return QueryTransformPipeline.from_config(self.config, llm)

    def _build_adaptive_pipeline(
        self, retriever, llm, reranker=None, rerank_top_k: int = 5
    ):
        """Build adaptive RAG pipeline from config (or None if disabled)."""
        adaptive_config = self.config.get("adaptive", {})
        if not adaptive_config.get("enabled", False):
            return None
        return AdaptiveRAGPipeline(
            retriever=retriever,
            llm=llm,
            max_retries=adaptive_config.get("max_retries", 2),
            relevance_threshold=adaptive_config.get("relevance_threshold", 0.5),
            enable_hallucination_check=adaptive_config.get("hallucination_check", False),
            reranker=reranker,
            rerank_top_k=rerank_top_k,
        )

    def _expand_parent_chunks(self, docs):
        """Expand child chunks to parent chunks if parent-child chunking was used."""
        if not docs:
            return docs
        # Check if any docs have parent_id metadata (parent-child chunking)
        has_parents = any(d.metadata.get("parent_id") for d in docs)
        if not has_parents:
            return docs

        try:
            from ..utils.chunking.parent_child_chunker import ParentChildChunker
            chunker = ParentChildChunker()
            return chunker.expand_to_parents(docs)
        except Exception as e:
            logger.warning("Parent expansion failed: %s, returning original docs", e)
            return docs

    def _parse_response(self, response: dict) -> tuple:
        """Extract answer text and source citations from chain response.

        Returns:
            (answer_text, source_docs) where source_docs is the raw document list
        """
        result = ""
        docs = []
        if "docs" in response:
            docs = response["docs"]
            for doc in docs:
                result += doc.page_content + "\n"
        elif "documents" in response:
            docs = response["documents"]
            for doc in docs:
                result += doc.page_content + "\n"
            if "answer" in response:
                result = response["answer"]
        return result, docs

    def _build_sources(self, docs: list) -> List[Dict[str, Any]]:
        """Build citation list from retrieved documents."""
        sources = []
        for i, doc in enumerate(docs):
            meta = doc.metadata if hasattr(doc, "metadata") else {}
            sources.append({
                "file_id": meta.get("file_id") or meta.get("unique_filename") or "",
                "filename": meta.get("filename", "unknown"),
                "chunk_id": meta.get("chunk_id", i),
                "chunk_method": meta.get("chunk_method", "unknown"),
                "hierarchy_level": meta.get("hierarchy_level"),
                "category": meta.get("category"),
                "relevance_score": meta.get("similarity_score"),
                "rerank_score": meta.get("rerank_score"),
                "mmr_score": meta.get("mmr_score"),
                "mmr_rank": meta.get("mmr_rank"),
                "hybrid_rrf_score": meta.get("hybrid_rrf_score"),
                "bm25_score": meta.get("bm25_score"),
                "retrieved_via_child": meta.get("retrieved_via_child"),
                # Structural locators (page / slide / sheet / code lines) for precise citations
                "header_path": meta.get("header_path"),
                "content_kind": meta.get("content_kind"),
                **{k: meta[k] for k in LOCATOR_KEYS if meta.get(k) is not None},
                "locator": format_locator(meta),
                "content": getattr(doc, "page_content", ""),
            })
        return sources

    # ── Sync query ─────────────────────────────────────────────────────

    @staticmethod
    async def _aclose_resource(obj: Any) -> None:
        """Safely close underlying httpx/AsyncOpenAI clients before temporary loop shutdown.

        Note: Do NOT close ChatAnthropic's shared `_async_client` because `langchain_anthropic`
        caches the underlying `httpx.AsyncClient` globally via `@lru_cache`
        (`_get_default_async_httpx_client`). Closing it permanently breaks all
        `ChatAnthropic` instances on the main event loop with
        `RuntimeError: Cannot send a request, as the client has been closed.`
        """
        if obj is None:
            return
        if type(obj).__name__ == "ChatAnthropic":
            return
        for attr in ("_async_client", "http_async_client"):
            client = getattr(obj, attr, None)
            if client is not None:
                close_fn = getattr(client, "close", None) or getattr(client, "aclose", None)
                if callable(close_fn):
                    try:
                        await close_fn()
                    except Exception:
                        pass
        async_client = getattr(obj, "async_client", None)
        if async_client is not None:
            inner = getattr(async_client, "_client", None) or async_client
            close_fn = getattr(inner, "close", None) or getattr(inner, "aclose", None)
            if callable(close_fn):
                try:
                    await close_fn()
                except Exception:
                    pass

    def query_sync(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Query documents synchronously using synchronous vectorstore and retriever."""
        query, collection_name = self._validate_query_context(context)

        embeddings = EmbeddingsFactory.create_embeddings(
            self.config.get("embeddings", {})
        )
        context_with_embeddings = {**context, "embeddings": embeddings}
        vector_provider = self._get_vector_provider(context)

        vectorstore = None
        try:
            vectorstore = VectorStoreFactory.get_existing_vectorstore_with_config(
                provider=vector_provider,
                embeddings=embeddings,
                collection_name=collection_name,
                config=self.config,
            )

            llm = LLMFactory.create_llm(self.config.get("llm", {}))
            retriever = self._build_retriever(context_with_embeddings, vectorstore, llm)
            chain = self._create_rag_chain(retriever, llm, context=context_with_embeddings)

            t0 = time.perf_counter()
            response = chain.invoke({"question": query})
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

            result, docs = self._parse_response(response)
        finally:
            if vectorstore is not None and hasattr(vectorstore, "close"):
                try:
                    vectorstore.close()
                except Exception:
                    pass

        reranking_meta = {}
        if docs and docs[0].metadata.get("rerank_provider"):
            reranking_meta = {
                "reranker": docs[0].metadata.get("rerank_provider"),
                "scores": [round(d.metadata.get("rerank_score", 0), 4) for d in docs],
            }

        return {
            "status": "success",
            "query": query,
            "answer": result,
            "collection_name": collection_name,
            "sources": self._build_sources(docs),
            "retrieval_metadata": {
                "chunks_returned": len(docs),
                "retrieval_time_ms": elapsed_ms,
                **reranking_meta,
            },
        }

    # ── Async query ────────────────────────────────────────────────────

    async def query_async(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Query documents asynchronously."""
        query, collection_name = self._validate_query_context(context)

        embeddings = EmbeddingsFactory.create_embeddings(
            self.config.get("embeddings", {})
        )
        context_with_embeddings = {**context, "embeddings": embeddings}
        vector_provider = self._get_vector_provider(context)

        vectorstore = None
        llm = None
        try:
            vectorstore = (
                await VectorStoreFactory.get_existing_vectorstore_async_with_config(
                    provider=vector_provider,
                    embeddings=embeddings,
                    collection_name=collection_name,
                    config=self.config,
                )
            )

            llm = LLMFactory.create_llm(self.config.get("llm", {}))
            retriever = await self._build_retriever_async(
                context_with_embeddings, vectorstore, llm
            )
            chain = self._create_rag_chain(retriever, llm, context=context_with_embeddings)

            t0 = time.perf_counter()
            response = await chain.ainvoke({"question": query})
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

            result, docs = self._parse_response(response)
        finally:
            if vectorstore is not None and hasattr(vectorstore, "aclose"):
                try:
                    await vectorstore.aclose()
                except Exception:
                    pass
            await self._aclose_resource(llm)
            await self._aclose_resource(embeddings)

        reranking_meta = {}
        if docs and docs[0].metadata.get("rerank_provider"):
            reranking_meta = {
                "reranker": docs[0].metadata.get("rerank_provider"),
                "scores": [round(d.metadata.get("rerank_score", 0), 4) for d in docs],
            }

        return {
            "status": "success",
            "query": query,
            "answer": result,
            "collection_name": collection_name,
            "sources": self._build_sources(docs),
            "retrieval_metadata": {
                "chunks_returned": len(docs),
                "retrieval_time_ms": elapsed_ms,
                **reranking_meta,
            },
        }
