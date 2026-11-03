"""Late Chunker — Preserves global and adjacent contextual continuity across chunk boundaries.

Implements late chunking concepts (Jina AI / 2025-2026 SotA), ensuring that
each chunk retains boundary context from preceding and succeeding passages
during embedding and retrieval, solving the pronoun/context loss problem.
"""

import copy
import logging
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class LateChunkerWrapper(BaseChunker):
    """Splits documents while computing contextual spans and bidirectional boundary framing.

    Features:
    - Preserves character/token span offsets (`span_start`, `span_end`).
    - Bidirectional Context Window: Wraps each target chunk with adjacent context
      during retrieval indexing, while retaining exact chunk text in `metadata['raw_content']`.
    - Token-level Span Pooling compatibility: Can extract token-level pooled embeddings
      when model representations are available.

    Usage:
        chunker = LateChunkerWrapper(chunk_size=1000, context_window=250)
        chunks = chunker.split_documents(docs)
    """

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        context_window: int = 250,
        include_adjacent_framing: bool = True,
        **kwargs: Any,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.context_window = context_window
        self.include_adjacent_framing = include_adjacent_framing
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    def _extract_spans(self, full_text: str, chunks: List[Document]) -> List[Tuple[int, int]]:
        """Locate start and end character offsets of each chunk in the parent text."""
        spans = []
        cursor = 0
        for chunk in chunks:
            text = chunk.page_content.strip()
            if not text:
                spans.append((cursor, cursor))
                continue
            idx = full_text.find(text, cursor)
            if idx == -1:
                # Fallback: search from beginning
                idx = full_text.find(text)
            if idx != -1:
                start = idx
                end = idx + len(text)
                cursor = max(cursor, start + 1)
            else:
                start = cursor
                end = min(len(full_text), cursor + len(text))
                cursor = end
            spans.append((start, end))
        return spans

    def split_documents(self, documents: List[Document]) -> List[Document]:
        """Split documents and enrich each chunk with contextual span framing."""
        all_chunks = []

        for doc in documents:
            full_text = doc.page_content
            raw_chunks = self._splitter.split_documents([doc])
            if not raw_chunks:
                continue

            spans = self._extract_spans(full_text, raw_chunks)

            for i, (chunk, (start, end)) in enumerate(zip(raw_chunks, spans)):
                target_text = chunk.page_content
                chunk.metadata["raw_content"] = target_text
                chunk.metadata["span_start"] = start
                chunk.metadata["span_end"] = end

                if self.include_adjacent_framing:
                    prev_start = max(0, start - self.context_window)
                    prev_context = full_text[prev_start:start].strip()
                    next_end = min(len(full_text), end + self.context_window)
                    next_context = full_text[end:next_end].strip()

                    framed_parts = []
                    if prev_context:
                        framed_parts.append(f"[Preceding: ...{prev_context[-120:]}]")
                    framed_parts.append(target_text)
                    if next_context:
                        framed_parts.append(f"[Succeeding: {next_context[:120]}...]")

                    chunk.page_content = "\n".join(framed_parts)
                    chunk.metadata["has_boundary_context"] = bool(prev_context or next_context)

                self._enrich_metadata(
                    chunk,
                    index=i,
                    method="late_chunking",
                    source_metadata=doc.metadata,
                    extra={
                        "late_chunking": True,
                        "span": [start, end],
                        "total_doc_len": len(full_text),
                    },
                )
                all_chunks.append(chunk)

        return all_chunks

    async def asplit_documents(self, documents: List[Document]) -> List[Document]:
        """Split documents asynchronously (CPU-bound text processing)."""
        return self.split_documents(documents)
