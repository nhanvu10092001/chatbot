"""Anthropic-style Contextual Chunker — situates each chunk within document context.

Implements Anthropic's Contextual Retrieval (2024/2025/2026), where each chunk
is enriched with a chunk-specific contextual description relative to the whole document
prior to embedding and BM25 indexing.
"""

import asyncio
import copy
import logging
from typing import Dict, List, Optional

from langchain_core.documents import Document
from langchain_core.language_models import BaseLLM
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base_chunker import BaseChunker

logger = logging.getLogger(__name__)

ANTHROPIC_CONTEXT_PROMPT = (
    "<document>\n"
    "{document_text}\n"
    "</document>\n"
    "Here is the chunk we want to situate within the whole document:\n"
    "<chunk>\n"
    "{chunk_text}\n"
    "</chunk>\n"
    "Please give a short, succinct context (1-2 sentences) to situate this chunk within the overall document "
    "for the purposes of improving search retrieval. Answer only with the context."
)

DEFAULT_DOC_SUMMARY_PROMPT = (
    "Provide a brief 2-sentence summary of the following document. "
    "Focus on the main topic, purpose, and key themes.\n\n"
    "Document:\n{text}\n\nSummary:"
)


class ContextualChunkerWrapper(BaseChunker):
    """Splits documents then enriches each chunk with Anthropic-style localized context.

    Features:
    - Chunk-specific contextual situating (Anthropic Contextual Retrieval).
    - Concurrent async processing with semaphore limit for fast indexing.
    - Caching and graceful fallbacks when LLM is unavailable or throttled.
    - Preserves `metadata['raw_content']` alongside the enriched `page_content`.

    Usage:
        chunker = ContextualChunkerWrapper(llm=llm, chunk_size=1000, chunk_specific=True)
        chunks = chunker.split_documents(docs)
        chunks = await chunker.asplit_documents(docs)
    """

    def __init__(
        self,
        llm: Optional[BaseLLM] = None,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        context_prompt: Optional[str] = None,
        chunk_specific: bool = True,
        max_doc_chars: int = 12000,
        concurrency: int = 6,
    ):
        self.llm = llm
        self.chunk_specific = chunk_specific
        self.max_doc_chars = max_doc_chars
        self.concurrency = concurrency
        self.context_prompt = context_prompt or (
            ANTHROPIC_CONTEXT_PROMPT if chunk_specific else DEFAULT_DOC_SUMMARY_PROMPT
        )
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        # Cache summaries/contexts by hash to avoid redundant LLM calls
        self._context_cache: Dict[int, str] = {}

    def _get_cache_key(self, doc_text: str, chunk_text: str = "") -> int:
        """Generate cache key from document excerpt and chunk text."""
        combined = f"{doc_text[:300]}::{chunk_text[:300]}".strip()
        return hash(combined)

    def _generate_chunk_context(self, doc_text: str, chunk_text: str) -> str:
        """Generate a chunk-specific contextual summary synchronously."""
        cache_key = self._get_cache_key(doc_text, chunk_text)
        if cache_key in self._context_cache:
            return self._context_cache[cache_key]

        if self.llm is None:
            context = doc_text[:150].strip()
            self._context_cache[cache_key] = context
            return context

        doc_truncated = doc_text[: self.max_doc_chars]
        if self.chunk_specific:
            prompt = self.context_prompt.format(
                document_text=doc_truncated,
                chunk_text=chunk_text[:1500],
            )
        else:
            prompt = self.context_prompt.format(text=doc_truncated)

        try:
            result = self.llm.invoke(prompt)
            content = result.content if hasattr(result, "content") else str(result)
            context = content.strip()
        except Exception as e:
            logger.warning("Context generation failed: %s. Using document prefix fallback.", e)
            context = doc_text[:150].strip()

        self._context_cache[cache_key] = context
        return context

    async def _generate_chunk_context_async(
        self, doc_text: str, chunk_text: str, semaphore: asyncio.Semaphore
    ) -> str:
        """Generate a chunk-specific contextual summary asynchronously with semaphore."""
        cache_key = self._get_cache_key(doc_text, chunk_text)
        if cache_key in self._context_cache:
            return self._context_cache[cache_key]

        if self.llm is None:
            context = doc_text[:150].strip()
            self._context_cache[cache_key] = context
            return context

        doc_truncated = doc_text[: self.max_doc_chars]
        if self.chunk_specific:
            prompt = self.context_prompt.format(
                document_text=doc_truncated,
                chunk_text=chunk_text[:1500],
            )
        else:
            prompt = self.context_prompt.format(text=doc_truncated)

        async with semaphore:
            try:
                result = await self.llm.ainvoke(prompt)
                content = result.content if hasattr(result, "content") else str(result)
                context = content.strip()
            except Exception as e:
                logger.warning("Async context generation failed: %s. Using fallback.", e)
                context = doc_text[:150].strip()

        self._context_cache[cache_key] = context
        return context

    def split_documents(self, documents: List[Document]) -> List[Document]:
        """Split documents and enrich each chunk with contextual description."""
        all_chunks = []

        for doc in documents:
            raw_chunks = self._splitter.split_documents([doc])
            for i, chunk in enumerate(raw_chunks):
                raw_text = chunk.page_content
                context = self._generate_chunk_context(doc.page_content, raw_text)
                chunk.metadata["raw_content"] = raw_text
                chunk.metadata["chunk_context"] = context
                chunk.page_content = f"[Context: {context}]\n\n{raw_text}"

                self._enrich_metadata(
                    chunk,
                    index=i,
                    method="contextual",
                    source_metadata=doc.metadata,
                    extra={"has_context": True, "contextual_retrieval": True},
                )
                all_chunks.append(chunk)

        return all_chunks

    async def asplit_documents(self, documents: List[Document]) -> List[Document]:
        """Split documents and enrich each chunk concurrently using asyncio.gather."""
        all_chunks = []
        semaphore = asyncio.Semaphore(self.concurrency)

        for doc in documents:
            raw_chunks = self._splitter.split_documents([doc])
            if not raw_chunks:
                continue

            # Concurrently generate contexts for all chunks of the document
            context_tasks = [
                self._generate_chunk_context_async(doc.page_content, chunk.page_content, semaphore)
                for chunk in raw_chunks
            ]
            contexts = await asyncio.gather(*context_tasks, return_exceptions=False)

            for i, (chunk, context) in enumerate(zip(raw_chunks, contexts)):
                raw_text = chunk.page_content
                chunk.metadata["raw_content"] = raw_text
                chunk.metadata["chunk_context"] = context
                chunk.page_content = f"[Context: {context}]\n\n{raw_text}"

                self._enrich_metadata(
                    chunk,
                    index=i,
                    method="contextual",
                    source_metadata=doc.metadata,
                    extra={"has_context": True, "contextual_retrieval": True},
                )
                all_chunks.append(chunk)

        return all_chunks
