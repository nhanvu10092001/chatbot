"""Indexing service — handles document ingestion into vector stores.

Extracts the sync/async indexing logic from RAGPlugin into a focused service
with shared preparation logic to eliminate code duplication.
"""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from llm_utils_llm import EmbeddingsFactory, LLMFactory
from llm_utils_parser import detect_file_type_from_extension
from llm_utils_vector import VectorStoreManager as VectorStoreFactory

from ..factories import ChunkerFactory
from ..factories.chunking_profiles import resolve_chunking_profile
from ..utils import extract_file_content_async, extract_text_from_file, is_supported_file, TextCleaner
from ..utils.chunking import BaseChunker
from ..utils.chunking.structure import strip_page_markers
from ..utils.core import PipelineTimer

logger = logging.getLogger(__name__)


class IndexingService:
    """Handles document indexing (chunking + vector store insertion).

    Usage:
        svc = IndexingService(config)
        result = svc.index_sync(context)
        result = await svc.index_async(context)
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        cleaning_cfg = config.get("extraction", {}).get("cleaning", {})
        self._cleaner = TextCleaner(cleaning_cfg)

    # ── Shared preparation ─────────────────────────────────────────────

    def _validate_and_extract_file(self, context: Dict[str, Any]):
        """Validate file and return (file_obj, collection_name, filename, file_id)."""
        file_obj = context.get("context")
        text_content = context.get("text_content")
        if text_content is None and not is_supported_file(file_obj):
            raise ValueError(f"File type not supported: {getattr(file_obj, 'documents_name', 'unknown')}")
        default_coll = "documents"
        collection_name = getattr(file_obj, "collection_name", None) or context.get("collection_name") or default_coll
        filename = (
            context.get("filename")
            or getattr(file_obj, "documents_name", None)
            or getattr(file_obj, "name", None)
            or "unknown"
        )
        file_id = context.get("file_id") or getattr(file_obj, "file_id", None) or filename
        return file_obj, collection_name, filename, str(file_id)

    def _create_embeddings(self):
        """Create embeddings model from config."""
        embeddings_config = self.config.get("embeddings", {})
        return EmbeddingsFactory.create_embeddings(embeddings_config), embeddings_config

    def _create_llm(self):
        """Create LLM from config."""
        llm_config = self.config.get("llm", {})
        return LLMFactory.create_llm(llm_config)

    def _get_vector_provider(self, context: Dict[str, Any]) -> str:
        """Resolve the vector store provider."""
        return context.get("vector_provider") or self.config.get(
            "vector_store", {}
        ).get("provider", "qdrant")

    def _apply_doc_metadata(self, texts: List[Document], filename: str, file_id: Optional[str] = None):
        """Stamp each chunk with source file_id (UUIDv7) and filename metadata."""
        effective_id = str(file_id or filename)
        for text in texts:
            if not text.metadata:
                text.metadata = {}
            text.metadata["filename"] = filename
            text.metadata["file_id"] = effective_id
            text.metadata["unique_filename"] = effective_id

    # ── Shared post-extraction preparation ────────────────────────────

    @staticmethod
    def _cleaning_file_type(extraction_meta: Dict[str, Any], filename: str) -> str:
        """File type used for cleaning rules.

        Explicit ``extraction_meta["file_type"]`` (e.g. VLM path) wins; otherwise the
        extension decides so code keeps its indentation and PDFs get page-number cleanup.
        """
        explicit = extraction_meta.get("file_type")
        if explicit:
            return str(explicit)
        detected = detect_file_type_from_extension(filename or "")
        return detected if detected in ("code", "pdf") else "text"

    def _prepare_documents(
        self,
        content_string: str,
        extraction_meta: Dict[str, Any],
        metadata: Dict[str, Any],
        filename: str,
        file_id: str,
    ):
        """Clean extracted text and wrap it into a Document ready for chunking.

        Segment markers (``--- Page N ---``, ``<!-- Page N -->``, ``--- Slide N ---``,
        ``### Sheet: ...``) are preserved so structure-aware chunkers can attach
        page/slide/sheet locators to every chunk.

        Returns:
            (documents, display_text, raw_chars, cleaned_chars)
        """
        raw_chars = len(content_string)
        clean_type = self._cleaning_file_type(extraction_meta, filename)
        content_string = self._cleaner.clean(
            content_string, file_type=clean_type, preserve_segment_markers=True
        )
        cleaned_chars = len(content_string)
        display_text = strip_page_markers(content_string)

        doc_meta = dict(metadata or {})
        doc_meta.setdefault("filename", filename)
        doc_meta.setdefault("file_id", file_id)
        documents = (
            [Document(page_content=content_string, metadata=doc_meta)]
            if content_string and content_string.strip()
            else []
        )
        return documents, display_text, raw_chars, cleaned_chars

    def resolve_chunking_config(
        self, filename: str, file_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """Resolve a per-data-type chunking config (``provider: "profile"``).

        Uses the embedding model as tokenizer for token-based sizing. Tunable via
        ``chunking.profile`` in the RAG config::

            chunking:
              profile:
                length_unit: tokens        # or chars
                tokenizer: null            # default: embeddings model id
                overrides: {code: {child_chunk_size: 500}}
        """
        profile_cfg = (self.config.get("chunking", {}) or {}).get("profile", {}) or {}
        tokenizer = profile_cfg.get("tokenizer")
        if not tokenizer:
            emb_cfg = self.config.get("embeddings", {}) or {}
            provider = emb_cfg.get("provider", "")
            provider_cfg = emb_cfg.get(provider, {}) if isinstance(emb_cfg.get(provider), dict) else {}
            tokenizer = provider_cfg.get("model") or emb_cfg.get("model")
        return resolve_chunking_profile(
            filename,
            file_type,
            length_unit=profile_cfg.get("length_unit", "tokens"),
            tokenizer=tokenizer,
            overrides=profile_cfg.get("overrides"),
        )

    def _effective_chunking_config(
        self, filename: str, chunking_override: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        chunking_config = chunking_override or self.config.get("chunking", {})
        if (chunking_config or {}).get("provider") == "profile":
            return self.resolve_chunking_config(filename, chunking_config.get("file_type"))
        return chunking_config

    # ── Chunking ───────────────────────────────────────────────────────

    def _chunk_documents(
        self,
        documents: List[Document],
        embeddings,
        llm,
        filename: str = "",
        chunking_override: Optional[Dict[str, Any]] = None,
    ) -> List[Document]:
        """Chunk documents using the configured strategy (sync)."""
        chunking_config = self._effective_chunking_config(filename, chunking_override)
        try:
            chunker = ChunkerFactory.create_chunker(
                config=chunking_config, embeddings=embeddings, llm=llm,
                filename=filename,
            )
            return chunker.split_documents(documents)
        except ValueError:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunking_config.get("chunk_size", 1000),
                chunk_overlap=chunking_config.get("chunk_overlap", 200),
            )
            return splitter.split_documents(documents)

    async def _chunk_documents_async(
        self,
        documents: List[Document],
        embeddings,
        llm,
        filename: str = "",
        chunking_override: Optional[Dict[str, Any]] = None,
    ) -> List[Document]:
        """Chunk documents using the configured strategy (async)."""
        chunking_config = self._effective_chunking_config(filename, chunking_override)
        try:
            chunker = ChunkerFactory.create_chunker(
                config=chunking_config, embeddings=embeddings, llm=llm,
                filename=filename,
            )
            if hasattr(chunker, "asplit_documents"):
                return await chunker.asplit_documents(documents)
            else:
                return chunker.split_documents(documents)
        except ValueError:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunking_config.get("chunk_size", 1000),
                chunk_overlap=chunking_config.get("chunk_overlap", 200),
            )
            return splitter.split_documents(documents)

    # ── Sync indexing ──────────────────────────────────────────────────

    def index_sync(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Index documents synchronously."""
        timer = PipelineTimer()
        check_cancellation = context.get("check_cancellation")
        if check_cancellation:
            check_cancellation()

        file_obj, collection_name, filename, file_id = self._validate_and_extract_file(context)

        with timer.stage("extraction"):
            if context.get("text_content") is not None:
                content_string = str(context.get("text_content") or "")
                extraction_meta = context.get("extraction_metadata") or {"file_type": "text", "extractor": "direct"}
                metadata = context.get("metadata") or {}
            else:
                try:
                    content_string, extraction_meta = extract_text_from_file(file_obj, config=self.config)
                    metadata = file_obj.metadata if hasattr(file_obj, "metadata") else {}
                except Exception as e:
                    raise ValueError(f"Error extracting content from File object: {e}")

        if check_cancellation:
            check_cancellation()

        with timer.stage("cleaning"):
            documents, display_text, raw_chars, cleaned_chars = self._prepare_documents(
                content_string, extraction_meta, metadata, filename, file_id
            )

        if check_cancellation:
            check_cancellation()

        with timer.stage("embedding_init"):
            embeddings, _ = self._create_embeddings()
            llm = self._create_llm()

        vector_provider = self._get_vector_provider(context)

        chunking_override = context.get("chunking_config")
        with timer.stage("chunking"):
            texts = (
                self._chunk_documents(
                    documents,
                    embeddings,
                    llm=llm,
                    filename=filename,
                    chunking_override=chunking_override,
                )
                if documents
                else []
            )
            texts = [t for t in texts if t.page_content and t.page_content.strip()]
            self._apply_doc_metadata(texts, filename, file_id=file_id)

        if check_cancellation:
            check_cancellation()

        uuids = []
        if texts:
            with timer.stage("vectorstore_create"):
                vectorstore = VectorStoreFactory.create_vectorstore_with_config(
                    provider=vector_provider,
                    embeddings=embeddings,
                    collection_name=collection_name,
                    config=self.config,
                )

            if check_cancellation:
                check_cancellation()

            with timer.stage("vectorstore_insert"):
                try:
                    added = VectorStoreFactory.add_documents_to_vectorstore(
                        vectorstore=vectorstore, documents=texts
                    )
                    uuids = added if isinstance(added, list) else []
                except Exception as e:
                    logger.error("Failed to add documents to vectorstore: %s", e)
                    raise
                finally:
                    if hasattr(vectorstore, "close"):
                        vectorstore.close()
        else:
            logger.warning(
                "indexing.empty_content collection=%s file_id=%s filename=%s — skipping vectorstore insert",
                collection_name, file_id, filename,
            )

        logger.info(
            "indexing.completed collection=%s file_id=%s chunks=%d total=%.1fms",
            collection_name, file_id, len(texts), timer.total_ms,
        )

        return {
            "status": "success",
            "file_id": file_id,
            "indexed_documents": len(texts),
            "collection_name": collection_name,
            "vector_provider": vector_provider,
            "uuids": uuids,
            "timings": timer.timings,
            "chunking_metadata": BaseChunker.compute_stats(texts),
            "chunking_config": self._effective_chunking_config(filename, context.get("chunking_config")),
            "extraction_metadata": {
                "raw_chars": raw_chars,
                "cleaned_chars": cleaned_chars,
                "char_count": cleaned_chars,
                "content_preview": display_text[:2500],
                "extracted_text": display_text[:80000],
                **extraction_meta,
            },
        }

    # ── Async indexing ─────────────────────────────────────────────────

    @staticmethod
    async def _aclose_resource(obj: Any) -> None:
        """Safely close underlying httpx/AsyncOpenAI clients before temporary loop shutdown.

        Note: Do NOT close ChatAnthropic's shared `_async_client` because `langchain_anthropic`
        caches the underlying `httpx.AsyncClient` globally via `@lru_cache`
        (`_get_default_async_httpx_client`).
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

    async def index_async(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Index documents asynchronously with batched concurrent insertion."""
        timer = PipelineTimer()
        check_cancellation = context.get("check_cancellation")
        if check_cancellation:
            check_cancellation()

        file_obj, collection_name, filename, file_id = self._validate_and_extract_file(context)

        with timer.stage("extraction"):
            if context.get("text_content") is not None:
                content_string = str(context.get("text_content") or "")
                extraction_meta = context.get("extraction_metadata") or {"file_type": "text", "extractor": "direct"}
                metadata = context.get("metadata") or {}
            else:
                try:
                    content_string, extraction_meta = await extract_file_content_async(file_obj, config=self.config)
                    metadata = file_obj.metadata if hasattr(file_obj, "metadata") else {}
                except Exception as e:
                    raise ValueError(f"Error extracting content from File object: {e}")

        if check_cancellation:
            check_cancellation()

        with timer.stage("cleaning"):
            documents, display_text, raw_chars, cleaned_chars = self._prepare_documents(
                content_string, extraction_meta, metadata, filename, file_id
            )

        if check_cancellation:
            check_cancellation()

        with timer.stage("embedding_init"):
            embeddings, embeddings_config = self._create_embeddings()
            llm = self._create_llm()

        vector_provider = self._get_vector_provider(context)

        vectorstore = None
        uuids = []
        try:
            chunking_override = context.get("chunking_config")
            with timer.stage("chunking"):
                texts = (
                    await self._chunk_documents_async(
                        documents,
                        embeddings,
                        llm=llm,
                        filename=filename,
                        chunking_override=chunking_override,
                    )
                    if documents
                    else []
                )
                texts = [t for t in texts if t.page_content and t.page_content.strip()]
                self._apply_doc_metadata(texts, filename, file_id=file_id)

            if check_cancellation:
                check_cancellation()

            if texts:
                with timer.stage("vectorstore_create"):
                    vectorstore = await VectorStoreFactory.create_vectorstore_async_with_config(
                        provider=vector_provider,
                        embeddings=embeddings,
                        collection_name=collection_name,
                        config=self.config,
                    )

                if check_cancellation:
                    check_cancellation()

                async def add_batch(batch_docs):
                    if check_cancellation:
                        check_cancellation()
                    return await VectorStoreFactory.add_documents_to_vectorstore_async(
                        vectorstore=vectorstore, documents=batch_docs
                    )

                batch_size = embeddings_config.get(
                    embeddings_config.get("provider", ""), {}
                )
                if isinstance(batch_size, dict):
                    batch_size = batch_size.get("indexing_batch_size", 100)
                else:
                    batch_size = 100

                with timer.stage("vectorstore_insert"):
                    batches = [texts[i : i + batch_size] for i in range(0, len(texts), batch_size)]
                    batch_uuids = await asyncio.gather(*[add_batch(b) for b in batches])
                    uuids = [uid for batch in batch_uuids if isinstance(batch, list) for uid in batch]
            else:
                logger.warning(
                    "indexing.async.empty_content collection=%s file_id=%s filename=%s — skipping vectorstore insert",
                    collection_name, file_id, filename,
                )
        finally:
            if vectorstore is not None and hasattr(vectorstore, "aclose"):
                try:
                    await vectorstore.aclose()
                except Exception:
                    pass
            await self._aclose_resource(llm)
            await self._aclose_resource(embeddings)

        logger.info(
            "indexing.async.completed collection=%s file_id=%s chunks=%d total=%.1fms",
            collection_name, file_id, len(texts), timer.total_ms,
        )

        return {
            "status": "success",
            "file_id": file_id,
            "indexed_documents": len(texts),
            "collection_name": collection_name,
            "vector_provider": vector_provider,
            "uuids": uuids or [],
            "timings": timer.timings,
            "chunking_metadata": BaseChunker.compute_stats(texts),
            "chunking_config": self._effective_chunking_config(filename, context.get("chunking_config")),
            "extraction_metadata": {
                "raw_chars": raw_chars,
                "cleaned_chars": cleaned_chars,
                "char_count": cleaned_chars,
                "content_preview": display_text[:2500],
                "extracted_text": display_text[:80000],
                **extraction_meta,
            },
        }
