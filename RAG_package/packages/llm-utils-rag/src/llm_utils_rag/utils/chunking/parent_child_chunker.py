"""Parent-Child chunker — creates hierarchical chunks for better context retrieval.

Creates a two-level hierarchy:
- **Parent chunks** (large): Provide broad context for LLM generation
- **Child chunks** (small): Optimized for precise vector similarity search

At query time, child chunks are retrieved via vector search, then expanded
to their parent chunk before being sent to the LLM, giving much richer context.
"""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class ParentChildChunker(BaseChunker):
    """Hierarchical chunker that creates parent/child document pairs.

    Usage:
        chunker = ParentChildChunker(
            parent_chunk_size=2000,
            parent_chunk_overlap=200,
            child_chunk_size=500,
            child_chunk_overlap=50,
        )
        # Returns CHILD chunks (with parent_id and parent_content in metadata)
        child_chunks = chunker.split_documents(docs)

        # At query time, use expand_to_parents() to get full parent context
        parent_docs = chunker.expand_to_parents(retrieved_child_chunks)
    """

    # Shared process-wide cache of parent documents (key: parent_id -> Document)
    _shared_parent_store: Dict[str, Document] = {}

    def __init__(
        self,
        parent_chunk_size: int = 5000,
        parent_chunk_overlap: int = 500,
        child_chunk_size: int = 1000,
        child_chunk_overlap: int = 100,
        config: Optional[Dict[str, Any]] = None,
    ):
        self.parent_chunk_size = parent_chunk_size
        self.parent_chunk_overlap = parent_chunk_overlap
        self.child_chunk_size = child_chunk_size
        self.child_chunk_overlap = child_chunk_overlap
        self.config = config or {}

        parent_separators = self.config.get("parent_separators") or [
            "\n# ",
            "\n## ",
            "\n### ",
            "\n#### ",
            "\n\n$$",
            "\n\n",
            "\n",
            " ",
            "",
        ]
        child_separators = self.config.get("child_separators") or [
            "\n\n",
            "\n",
            ". ",
            " ",
            "",
        ]
        self._parent_splitter = RecursiveCharacterTextSplitter(
            chunk_size=parent_chunk_size,
            chunk_overlap=parent_chunk_overlap,
            separators=parent_separators,
        )
        self._child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=child_chunk_size,
            chunk_overlap=child_chunk_overlap,
            separators=child_separators,
        )

        # Instance reference backed by shared store for seamless cross-instance lookup
        self._parent_store: Dict[str, Document] = self._shared_parent_store

    @staticmethod
    def _extract_document_headings(text: str) -> List[Tuple[int, int, str]]:
        """Extract all markdown headings with (char_index, level, title)."""
        headings: List[Tuple[int, int, str]] = []
        if not text:
            return headings
        for m in re.finditer(r"^(#{1,6})\s+(.+)$", text, flags=re.MULTILINE):
            level = len(m.group(1))
            title = m.group(2).strip()
            headings.append((m.start(), level, title))
        return headings

    @staticmethod
    def _get_heading_hierarchy_at_pos(
        headings: List[Tuple[int, int, str]], pos: int
    ) -> Tuple[str, str, int]:
        """Compute the active header path, innermost section title, and level at character position.

        Returns:
            (header_path, section_title, level)
        """
        stack: List[Tuple[int, str]] = []
        for h_pos, level, title in headings:
            if h_pos > pos:
                break
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))

        if not stack:
            return "", "", 0
        header_path = " > ".join(t for _, t in stack)
        section_title = stack[-1][1]
        innermost_level = stack[-1][0]
        return header_path, section_title, innermost_level

    @staticmethod
    def _extract_table_header(parent_text: str) -> Optional[str]:
        """Extract Markdown table header (header line + separator line) if present in parent."""
        match = re.search(r"(\|[^\n]+\|\n\|[-:\s|]+\|)", parent_text)
        if match:
            return match.group(1).strip()
        return None

    def split_documents(self, documents: List[Document]) -> List[Document]:
        """Split documents into structure-aware parent/child hierarchy.

        Returns CHILD chunks (small, optimized for embedding search) with injected
        breadcrumb context and preserved Markdown table structures.
        Parent chunks are stored both in the shared in-memory store and embedded
        in child metadata (`parent_content`) for stateless expansion across restarts.
        """
        all_children = []

        for doc in documents:
            source_meta = doc.metadata.copy()
            full_text = doc.page_content or ""
            doc_headings = self._extract_document_headings(full_text)

            # Step 1: Create parent chunks
            parent_chunks = self._parent_splitter.split_documents([doc])
            parent_search_cursor = 0

            for parent_idx, parent in enumerate(parent_chunks):
                parent_id = self._generate_parent_id(parent.page_content, parent_idx)

                # Resolve parent heading path from document position
                parent_preview = parent.page_content[:120]
                parent_pos = full_text.find(parent_preview, parent_search_cursor)
                if parent_pos == -1:
                    parent_pos = parent_search_cursor
                else:
                    parent_search_cursor = parent_pos

                parent_header_path, parent_section, parent_level = self._get_heading_hierarchy_at_pos(
                    doc_headings, parent_pos + 5
                )

                has_table = bool(re.search(r"\|[^\n]+\|\n\|[-:\s|]+\|", parent.page_content))
                table_header = self._extract_table_header(parent.page_content) if has_table else None

                # Store parent for later expansion
                parent_meta = {
                    **source_meta,
                    "parent_id": parent_id,
                    "chunk_method": "parent_child",
                    "hierarchy_level": "parent",
                    "parent_index": parent_idx,
                    "parent_chunk_size": len(parent.page_content),
                    "total_parents": len(parent_chunks),
                    "header_path": parent_header_path,
                    "section_title": parent_section,
                    "header_level": parent_level,
                    "table_detected": has_table,
                }
                parent_doc = Document(
                    page_content=parent.page_content,
                    metadata=parent_meta,
                )
                self._parent_store[parent_id] = parent_doc
                self._shared_parent_store[parent_id] = parent_doc

                # Step 2: Split parent into child chunks
                child_chunks = self._child_splitter.split_documents(
                    [Document(page_content=parent.page_content, metadata={})]
                )
                child_search_cursor = 0
                parent_internal_headings = self._extract_document_headings(parent.page_content)

                for child_idx, child in enumerate(child_chunks):
                    child_id = f"{parent_id}_child_{child_idx}"
                    raw_child_text = child.page_content

                    # Determine child heading within parent
                    child_preview = raw_child_text[:80]
                    child_pos = parent.page_content.find(child_preview, child_search_cursor)
                    if child_pos == -1:
                        child_pos = child_search_cursor
                    else:
                        child_search_cursor = child_pos

                    child_path, child_section, child_level = self._get_heading_hierarchy_at_pos(
                        parent_internal_headings, child_pos + 5
                    )

                    if child_path:
                        if parent_header_path and parent_header_path not in child_path:
                            effective_header_path = f"{parent_header_path} > {child_path}"
                        else:
                            effective_header_path = child_path
                        effective_section = child_section
                        effective_level = child_level
                    else:
                        effective_header_path = parent_header_path
                        effective_section = parent_section
                        effective_level = parent_level

                    # Table row continuity: if child starts with table row but lacks header row, prepend table header
                    child_processed_text = raw_child_text
                    child_is_table_continuation = False
                    if (
                        table_header
                        and child_processed_text.lstrip().startswith("|")
                        and not re.search(r"\|[-:\s|]+\|", child_processed_text)
                    ):
                        child_processed_text = f"{table_header}\n{child_processed_text}"
                        child_is_table_continuation = True

                    # Breadcrumb context injection for dense vector & sparse BM25 retrieval
                    # (only inject if breadcrumb not already at start of text)
                    if effective_header_path and not child_processed_text.startswith("[Ngữ cảnh:"):
                        searchable_child_text = f"[Ngữ cảnh: {effective_header_path}]\n{child_processed_text}"
                    else:
                        searchable_child_text = child_processed_text

                    child.page_content = searchable_child_text

                    child_has_table = (
                        bool(re.search(r"\|[^\n]+\|\n\|[-:\s|]+\|", child_processed_text))
                        or child_is_table_continuation
                    )

                    enriched = self._enrich_metadata(
                        chunk=child,
                        index=len(all_children),
                        method="parent_child",
                        source_metadata=source_meta,
                        extra={
                            "parent_id": parent_id,
                            "parent_content": parent.page_content,
                            "child_id": child_id,
                            "hierarchy_level": "child",
                            "child_index": child_idx,
                            "parent_index": parent_idx,
                            "siblings_count": len(child_chunks),
                            "parent_chunk_size": len(parent.page_content),
                            "header_path": effective_header_path,
                            "section_title": effective_section,
                            "header_level": effective_level,
                            "table_detected": child_has_table,
                        },
                    )
                    all_children.append(enriched)

        logger.info(
            "ParentChild chunking: %d docs → %d parents → %d children "
            "(parent=%d chars, child=%d chars)",
            len(documents),
            len(self._parent_store),
            len(all_children),
            self.parent_chunk_size,
            self.child_chunk_size,
        )
        return all_children

    async def asplit_documents(self, documents: List[Document]) -> List[Document]:
        """Async version — delegates to sync (CPU-bound work)."""
        return self.split_documents(documents)

    def expand_to_parents(
        self,
        child_documents: List[Document],
        deduplicate: bool = True,
    ) -> List[Document]:
        """Expand retrieved child chunks to their parent chunks.

        Used at query time: after vector/hybrid search returns child chunks,
        this replaces them with their richer parent context from either the
        in-memory store or the stateless `parent_content` metadata field.

        Args:
            child_documents: Retrieved child chunks.
            deduplicate: Remove duplicate parents (when multiple children
                        from same parent are retrieved).

        Returns:
            List of parent documents with enriched metadata.
        """
        parents = []
        seen_parent_ids = set()

        for child in child_documents:
            parent_id = child.metadata.get("parent_id")
            if not parent_id:
                # Not a parent-child chunk, return as-is
                parents.append(child)
                continue

            if deduplicate and parent_id in seen_parent_ids:
                continue

            parent_doc = self._parent_store.get(parent_id) or self._shared_parent_store.get(parent_id)
            if parent_doc is None and child.metadata.get("parent_content"):
                base_meta = {
                    k: v
                    for k, v in child.metadata.items()
                    if k not in ("parent_content", "child_id", "child_index")
                }
                base_meta["hierarchy_level"] = "parent"
                parent_doc = Document(
                    page_content=child.metadata["parent_content"],
                    metadata=base_meta,
                )
                self._shared_parent_store[parent_id] = parent_doc

            if parent_doc:
                score_meta = {}
                for score_key in (
                    "similarity_score",
                    "bm25_score",
                    "hybrid_rrf_score",
                    "rerank_score",
                    "rerank_provider",
                    "relevance_grade",
                    "retrieval_method",
                    "filename",
                    "unique_filename",
                ):
                    if score_key in child.metadata and child.metadata[score_key] is not None:
                        score_meta[score_key] = child.metadata[score_key]

                expanded_meta = {
                    **parent_doc.metadata,
                    **score_meta,
                    "chunk_id": parent_doc.metadata.get(
                        "parent_index", child.metadata.get("chunk_id", 0)
                    ),
                    "retrieved_via_child": child.metadata.get("child_id"),
                    "child_similarity_score": child.metadata.get("similarity_score"),
                    "child_rerank_score": child.metadata.get("rerank_score"),
                }
                for meta_key in (
                    "header_path",
                    "section_title",
                    "header_level",
                    "table_detected",
                ):
                    if meta_key in child.metadata and meta_key not in expanded_meta:
                        expanded_meta[meta_key] = child.metadata[meta_key]
                expanded_meta.pop("parent_content", None)

                expanded = Document(
                    page_content=parent_doc.page_content,
                    metadata=expanded_meta,
                )
                parents.append(expanded)
                seen_parent_ids.add(parent_id)
            else:
                logger.warning(
                    "Parent %s not found in store or metadata, returning child as-is",
                    parent_id,
                )
                parents.append(child)

        logger.info(
            "Parent expansion: %d children → %d parents",
            len(child_documents),
            len(parents),
        )
        return parents

    def get_parent(self, parent_id: str) -> Optional[Document]:
        """Get a specific parent document by ID."""
        return self._parent_store.get(parent_id)

    @property
    def parent_count(self) -> int:
        """Number of parent documents in store."""
        return len(self._parent_store)

    @staticmethod
    def _generate_parent_id(content: str, index: int) -> str:
        """Generate a deterministic parent ID from content hash."""
        content_hash = hashlib.md5(content[:200].encode()).hexdigest()[:8]
        return f"parent_{content_hash}_{index}"
