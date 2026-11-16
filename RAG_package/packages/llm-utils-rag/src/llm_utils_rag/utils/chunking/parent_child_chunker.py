"""Parent-Child chunker — creates hierarchical chunks for better context retrieval.

Creates a two-level hierarchy:
- **Parent chunks** (large): Provide broad context for LLM generation
- **Child chunks** (small): Optimized for precise vector similarity search

At query time, child chunks are retrieved via vector search, then expanded
to their parent chunk before being sent to the LLM, giving much richer context.

Content-kind profiles (``config["content_kind"]``):
- ``text`` (default): Markdown-heading breadcrumbs, table header continuity.
- ``code``: language-aware separators (functions/classes first), enclosing-symbol
  breadcrumbs (``file.py > Class > method``), ``line_start``/``line_end`` metadata.
  Markdown heading detection is disabled (``# comment`` is not a heading).
- ``spreadsheet``: parents never span two sheets, children split on row boundaries,
  table header re-injected into every child (also across parent boundaries).
- ``presentation``: parents split on slide boundaries, slide-title breadcrumbs.

Every chunk also receives structural locators derived from extractor markers
(``page_start/page_end``, ``slide_start/slide_end``, ``sheet_name``) so citations can
point to the exact page / slide / sheet. Sizing can be in characters (default) or in
tokens of the embedding model (``config["length_unit"] = "tokens"``).
"""

from __future__ import annotations

import bisect
import hashlib
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base_chunker import BaseChunker
from .structure import (
    LOCATOR_KEYS,
    CodeSymbolIndex,
    find_segment_spans,
    get_length_function,
    line_range,
    locate_range,
    strip_page_markers,
)

logger = logging.getLogger(__name__)

_TABLE_HEADER_RE = re.compile(r"(\|[^\n]+\|\n\|[-:\s|]+\|)")
_TABLE_DETECT_RE = re.compile(r"\|[^\n]+\|\n\|[-:\s|]+\|")

_DEFAULT_PARENT_SEPARATORS = ["\n# ", "\n## ", "\n### ", "\n#### ", "\n\n$$", "\n\n", "\n", " ", ""]
_DEFAULT_CHILD_SEPARATORS = ["\n\n", "\n", ". ", " ", ""]

_KIND_SEPARATORS: Dict[str, Tuple[List[str], List[str]]] = {
    "spreadsheet": (
        ["\n### Sheet:", "\n## Sheet:", "\n\n", "\n", " ", ""],
        ["\n\n", "\n", " ", ""],
    ),
    "presentation": (
        ["\n--- Slide ", "\n\n", "\n", " ", ""],
        ["\n--- Slide ", "\n\n", "\n", ". ", " ", ""],
    ),
}

CONTENT_KINDS = ("text", "code", "spreadsheet", "presentation")


def _code_separators(language: Optional[str]) -> Optional[List[str]]:
    if not language:
        return None
    try:
        from .code_chunker import LANGUAGE_MAP

        lang_enum = LANGUAGE_MAP.get(language.lower())
        if lang_enum is None:
            return None
        return RecursiveCharacterTextSplitter.get_separators_for_language(lang_enum)
    except Exception as e:  # unsupported enum in installed langchain version
        logger.debug("No language separators for '%s': %s", language, e)
        return None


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

        # Code / token-sized variant
        chunker = ParentChildChunker(
            parent_chunk_size=1500, child_chunk_size=400,
            config={"content_kind": "code", "language": "python",
                    "length_unit": "tokens", "tokenizer": "nomic-ai/nomic-embed-text-v1.5"},
        )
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
        length_function: Optional[Callable[[str], int]] = None,
    ):
        self.parent_chunk_size = parent_chunk_size
        self.parent_chunk_overlap = parent_chunk_overlap
        self.child_chunk_size = child_chunk_size
        self.child_chunk_overlap = child_chunk_overlap
        self.config = config or {}

        kind = str(self.config.get("content_kind") or "text").lower()
        self.content_kind = kind if kind in CONTENT_KINDS else "text"
        self.language: Optional[str] = self.config.get("language")
        self.length_unit: str = str(self.config.get("length_unit") or "chars").lower()
        self.tokenizer: Optional[str] = self.config.get("tokenizer")
        self.track_segments: bool = bool(self.config.get("track_segments", True))

        self._length = length_function or get_length_function(self.length_unit, self.tokenizer)

        parent_separators, child_separators = self._resolve_separators()
        self._parent_splitter = RecursiveCharacterTextSplitter(
            chunk_size=parent_chunk_size,
            chunk_overlap=parent_chunk_overlap,
            separators=parent_separators,
            length_function=self._length,
        )
        self._child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=child_chunk_size,
            chunk_overlap=child_chunk_overlap,
            separators=child_separators,
            length_function=self._length,
        )

        # Instance reference backed by shared store for seamless cross-instance lookup
        self._parent_store: Dict[str, Document] = self._shared_parent_store

    def _resolve_separators(self) -> Tuple[List[str], List[str]]:
        parent_seps: Optional[List[str]] = None
        child_seps: Optional[List[str]] = None
        if self.content_kind == "code":
            lang_seps = _code_separators(self.language)
            if lang_seps:
                parent_seps, child_seps = list(lang_seps), list(lang_seps)
            else:
                parent_seps = ["\n\n\n", "\n\n", "\n", " ", ""]
                child_seps = ["\n\n", "\n", " ", ""]
        elif self.content_kind in _KIND_SEPARATORS:
            parent_seps, child_seps = (list(s) for s in _KIND_SEPARATORS[self.content_kind])

        parent_seps = self.config.get("parent_separators") or parent_seps or list(_DEFAULT_PARENT_SEPARATORS)
        child_seps = self.config.get("child_separators") or child_seps or list(_DEFAULT_CHILD_SEPARATORS)
        return parent_seps, child_seps

    # ── Structure helpers ──────────────────────────────────────────────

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
        match = _TABLE_HEADER_RE.search(parent_text)
        if match:
            return match.group(1).strip()
        return None

    @staticmethod
    def _index_table_headers(text: str) -> Tuple[List[int], List[str]]:
        """Positions (end offsets) and texts of all Markdown table headers in the document."""
        ends: List[int] = []
        headers: List[str] = []
        for m in _TABLE_HEADER_RE.finditer(text or ""):
            ends.append(m.end())
            headers.append(m.group(1).strip())
        return ends, headers

    @staticmethod
    def _table_header_before(index: Tuple[List[int], List[str]], pos: int) -> Optional[str]:
        ends, headers = index
        i = bisect.bisect_right(ends, pos) - 1
        return headers[i] if i >= 0 else None

    @staticmethod
    def _starts_mid_table(text: str) -> bool:
        stripped = text.lstrip()
        return stripped.startswith("|") and not _TABLE_DETECT_RE.match(stripped)

    @staticmethod
    def _csv_header(text: str) -> Optional[str]:
        """First line of delimited text (CSV/TSV) when it looks like a header row."""
        first = (text or "").lstrip().split("\n", 1)[0].strip()
        if first and len(first) <= 1000 and ("," in first or "\t" in first or ";" in first):
            return first
        return None

    @staticmethod
    def _slide_titles(text: str, spans) -> Dict[int, str]:
        """Map slide number → first non-empty line after the slide marker."""
        titles: Dict[int, str] = {}
        for s in spans:
            if s.kind != "slide":
                continue
            body = text[s.start : s.end].split("\n", 1)
            rest = body[1] if len(body) > 1 else ""
            for line in rest.splitlines():
                line = line.strip()
                if line:
                    titles[int(s.value)] = line[:80]
                    break
        return titles

    def _locate(self, full_text: str, spans, start: int, end: int) -> Dict[str, Any]:
        loc = locate_range(spans, start, end)
        if self.content_kind == "code":
            loc["line_start"], loc["line_end"] = line_range(full_text, start, end)
        return loc

    # ── Splitting ──────────────────────────────────────────────────────

    def split_documents(self, documents: List[Document]) -> List[Document]:
        """Split documents into structure-aware parent/child hierarchy.

        Returns CHILD chunks (small, optimized for embedding search) with injected
        breadcrumb context and preserved Markdown table structures.
        Parent chunks are stored both in the shared in-memory store and embedded
        in child metadata (`parent_content`) for stateless expansion across restarts.
        """
        all_children: List[Document] = []
        is_code = self.content_kind == "code"
        token_mode = self.length_unit == "tokens"

        for doc in documents:
            source_meta = doc.metadata.copy()
            full_text = doc.page_content or ""
            display_name = str(source_meta.get("filename") or source_meta.get("source") or "")
            id_namespace = str(source_meta.get("file_id") or display_name)

            doc_headings = [] if is_code else self._extract_document_headings(full_text)
            spans = find_segment_spans(full_text) if (self.track_segments and not is_code) else []
            symbol_index = CodeSymbolIndex(full_text, self.language) if is_code else None
            table_index = self._index_table_headers(full_text) if not is_code else ([], [])
            slide_titles = self._slide_titles(full_text, spans) if self.content_kind == "presentation" else {}
            csv_header = self._csv_header(full_text) if (self.content_kind == "spreadsheet" and not table_index[0]) else None

            # Step 1: Create parent chunks
            parent_texts = self._parent_splitter.split_text(full_text)
            parent_search_cursor = 0

            for parent_idx, raw_parent_text in enumerate(parent_texts):
                parent_id = self._generate_parent_id(raw_parent_text, parent_idx, namespace=id_namespace)

                # Resolve parent position in the source document
                parent_preview = raw_parent_text[:120]
                parent_pos = full_text.find(parent_preview, parent_search_cursor)
                if parent_pos == -1:
                    parent_pos = parent_search_cursor
                else:
                    parent_search_cursor = parent_pos
                parent_end = parent_pos + len(raw_parent_text)

                parent_locator = self._locate(full_text, spans, parent_pos, parent_end)

                # Breadcrumbs for the parent
                if is_code:
                    enclosing = symbol_index.path_at(parent_pos) if symbol_index else ""
                    parent_header_path = " > ".join(p for p in (display_name, enclosing) if p)
                    parent_section = enclosing.split(" > ")[-1] if enclosing else ""
                    parent_level = 0
                else:
                    parent_header_path, parent_section, parent_level = self._get_heading_hierarchy_at_pos(
                        doc_headings, parent_pos + 5
                    )

                # Table continuity across parent boundaries (large sheets / long tables)
                parent_text = strip_page_markers(raw_parent_text) if spans else raw_parent_text
                inherited_header = None
                if not is_code and self._starts_mid_table(parent_text):
                    inherited_header = self._table_header_before(table_index, parent_pos)
                    if inherited_header:
                        parent_text = f"{inherited_header}\n{parent_text.lstrip()}"

                has_table = bool(_TABLE_DETECT_RE.search(parent_text))

                # Store parent for later expansion
                parent_meta = {
                    **source_meta,
                    **parent_locator,
                    "parent_id": parent_id,
                    "chunk_method": "parent_child",
                    "content_kind": self.content_kind,
                    "hierarchy_level": "parent",
                    "parent_index": parent_idx,
                    "parent_chunk_size": len(parent_text),
                    "total_parents": len(parent_texts),
                    "header_path": parent_header_path,
                    "section_title": parent_section,
                    "header_level": parent_level,
                    "table_detected": has_table,
                }
                parent_doc = Document(page_content=parent_text, metadata=parent_meta)
                self._parent_store[parent_id] = parent_doc
                self._shared_parent_store[parent_id] = parent_doc

                # Step 2: Split parent into child chunks (on the RAW text so offsets stay exact)
                child_texts = self._child_splitter.split_text(raw_parent_text)
                child_search_cursor = 0
                parent_internal_headings = [] if is_code else self._extract_document_headings(raw_parent_text)
                children_of_parent: List[Document] = []

                for child_idx, raw_child_text in enumerate(child_texts):
                    child_id = f"{parent_id}_child_{child_idx}"

                    child_preview = raw_child_text[:80]
                    child_pos = raw_parent_text.find(child_preview, child_search_cursor)
                    if child_pos == -1:
                        child_pos = child_search_cursor
                    else:
                        child_search_cursor = child_pos
                    abs_start = parent_pos + child_pos
                    abs_end = abs_start + len(raw_child_text)

                    child_locator = self._locate(full_text, spans, abs_start, abs_end)

                    child_processed_text = strip_page_markers(raw_child_text) if spans else raw_child_text
                    if not child_processed_text.strip():
                        continue

                    code_symbols: List[str] = []
                    if is_code:
                        enclosing = symbol_index.path_at(abs_start) if symbol_index else ""
                        code_symbols = symbol_index.definitions_in(abs_start, abs_end) if symbol_index else []
                        if not enclosing and code_symbols:
                            enclosing = code_symbols[0]
                        effective_header_path = " > ".join(p for p in (display_name, enclosing) if p)
                        effective_section = enclosing.split(" > ")[-1] if enclosing else ""
                        effective_level = 0
                    else:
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

                        if not effective_header_path and child_locator.get("slide_start") is not None:
                            s_no = child_locator["slide_start"]
                            title = slide_titles.get(s_no, "")
                            effective_header_path = f"Slide {s_no}: {title}" if title else f"Slide {s_no}"
                            effective_section = title or f"Slide {s_no}"

                    # Table row continuity: if child starts with table row but lacks header row, prepend header
                    child_is_table_continuation = False
                    if not is_code and self._starts_mid_table(child_processed_text):
                        header = self._table_header_before(table_index, abs_start)
                        if header:
                            child_processed_text = f"{header}\n{child_processed_text.lstrip()}"
                            child_is_table_continuation = True
                    elif csv_header and abs_start > 0 and not child_processed_text.startswith(csv_header):
                        child_processed_text = f"{csv_header}\n{child_processed_text.lstrip()}"
                        child_is_table_continuation = True

                    # Breadcrumb context injection for dense vector & sparse BM25 retrieval
                    if effective_header_path and not child_processed_text.startswith("[Ngữ cảnh:"):
                        searchable_child_text = f"[Ngữ cảnh: {effective_header_path}]\n{child_processed_text}"
                    else:
                        searchable_child_text = child_processed_text

                    child_has_table = (
                        bool(_TABLE_DETECT_RE.search(child_processed_text)) or child_is_table_continuation
                    )

                    extra: Dict[str, Any] = {
                        **child_locator,
                        "parent_id": parent_id,
                        "parent_content": parent_text,
                        "parent_locator": parent_locator,
                        "child_id": child_id,
                        "content_kind": self.content_kind,
                        "hierarchy_level": "child",
                        "child_index": child_idx,
                        "parent_index": parent_idx,
                        "parent_chunk_size": len(parent_text),
                        "header_path": effective_header_path,
                        "section_title": effective_section,
                        "header_level": effective_level,
                        "table_detected": child_has_table,
                    }
                    if is_code:
                        extra["code_language"] = self.language or ""
                        extra["code_symbols"] = code_symbols
                    if token_mode:
                        extra["chunk_tokens"] = self._length(searchable_child_text)

                    child = Document(page_content=searchable_child_text, metadata={})
                    enriched = self._enrich_metadata(
                        chunk=child,
                        index=len(all_children),
                        method="parent_child",
                        source_metadata=source_meta,
                        extra=extra,
                    )
                    children_of_parent.append(enriched)
                    all_children.append(enriched)

                for c in children_of_parent:
                    c.metadata["siblings_count"] = len(children_of_parent)

        logger.info(
            "ParentChild chunking [%s/%s]: %d docs → %d children "
            "(parent=%d, child=%d %s)",
            self.content_kind,
            self.language or "-",
            len(documents),
            len(all_children),
            self.parent_chunk_size,
            self.child_chunk_size,
            self.length_unit,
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
                    if k not in ("parent_content", "child_id", "child_index", "parent_locator", "code_symbols")
                    and k not in LOCATOR_KEYS
                }
                parent_locator = child.metadata.get("parent_locator")
                if isinstance(parent_locator, dict):
                    base_meta.update(parent_locator)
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
                expanded_meta.pop("parent_locator", None)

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
    def _generate_parent_id(content: str, index: int, namespace: str = "") -> str:
        """Generate a deterministic parent ID from content hash.

        ``namespace`` (file_id / filename) prevents collisions in the process-wide parent
        store when two files share identical openings (license headers, templates).
        """
        content_hash = hashlib.md5(f"{namespace}\x00{content[:200]}".encode()).hexdigest()[:8]
        return f"parent_{content_hash}_{index}"
