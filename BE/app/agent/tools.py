"""LangChain tool definitions for SOTA Multi-Stage Agentic RAG retrieval."""

import logging
from typing import Optional

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from langchain_core.runnables import RunnableConfig

from app.services.registry import get_services

logger = logging.getLogger(__name__)


class ListDocumentsInput(BaseModel):
    """Input schema for listing indexed documents."""

    status_filter: Optional[str] = Field(
        default=None,
        description=(
            "Optional status filter (e.g., 'indexed', 'processing', 'failed'). "
            "Leave empty to list all documents."
        ),
    )


class SearchDocumentsInput(BaseModel):
    """Input schema for the multi-stage hybrid document search tool."""

    query: str = Field(
        description=(
            "A clear, specific search query or sub-question to retrieve relevant passages "
            "from the uploaded documents via Hybrid (Dense + BM25 RRF) Search and Cross-Encoder Reranking."
        )
    )
    filename_filter: Optional[str] = Field(
        default=None,
        description=(
            "Optional exact filename (e.g., 'report.pdf') to restrict search to a single document. "
            "Use `list_indexed_documents` first if you need to check available filenames."
        ),
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Number of top reranked passages to return (default: 5, max: 15).",
    )


class GetDocumentChunksInput(BaseModel):
    """Input schema for reading sequential chunks of a specific document."""

    filename: str = Field(
        description="Exact filename of the document to read sequentially (e.g., 'contract.pdf')."
    )
    limit: int = Field(
        default=6,
        ge=1,
        le=20,
        description="Maximum number of sequential passages to retrieve (default: 6, max: 20).",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Zero-based chunk offset for pagination through the document (default: 0).",
    )


def list_indexed_documents(
    status_filter: Optional[str] = None,
    config: Optional[RunnableConfig] = None,
) -> str:
    """List all uploaded documents in the knowledge base along with their indexing status and chunk count."""
    from app.services.document_service import list_documents

    logger.info(f"Agent is listing documents (status_filter={status_filter})")
    try:
        docs = list_documents()
        if status_filter:
            docs = [d for d in docs if d.get("status") == status_filter.strip().lower()]

        if not docs:
            return "No documents found in the knowledge base."

        lines = [f"Total documents ({len(docs)}):"]
        for d in docs:
            lines.append(
                f"- Filename: '{d['filename']}' | Status: {d['status']} | "
                f"Chunks: {d.get('entity_count', 0)} | Uploaded: {d.get('created_at', 'N/A')}"
            )
        return "\n".join(lines)
    except Exception as e:
        logger.error(f"Error listing indexed documents: {e}", exc_info=True)
        return f"Error listing indexed documents: {str(e)}"


def search_documents(
    query: str,
    filename_filter: Optional[str] = None,
    top_k: int = 5,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Search the knowledge base using the SOTA Hybrid (Dense + BM25 RRF) + Cross-Encoder Reranking + Parent-Child Expansion pipeline."""
    services = get_services()
    clean_filter = filename_filter.strip() if filename_filter and filename_filter.strip() else None
    safe_top_k = max(1, min(int(top_k or 5), 15))

    logger.info(
        f"Agent is searching documents for: '{query}' (filename_filter={clean_filter}, top_k={safe_top_k})"
    )
    try:
        query_ctx = {
            "action": "query",
            "query": query,
            "collection_name": "documents",
            "top_k": safe_top_k,
        }
        if clean_filter:
            query_ctx["filename"] = clean_filter

        res = services.query_service.query_sync(query_ctx)
        if res.get("status") == "error":
            return f"Query: '{query}'. Error searching documents: {res.get('error')}"

        sources = res.get("sources", [])
        answer = res.get("answer", "").strip()
        meta = res.get("retrieval_metadata", {})

        if not sources and not answer:
            filter_note = f" (filtered by filename='{clean_filter}')" if clean_filter else ""
            return f"Query: '{query}'{filter_note}. Result: No relevant document passages found."

        header_parts = [
            f"Query: '{query}'",
            f"Passages returned: {len(sources)}",
            f"Latency: {meta.get('retrieval_time_ms', 0)}ms",
        ]
        if clean_filter:
            header_parts.append(f"Filter: filename='{clean_filter}'")
        if meta.get("reranker"):
            header_parts.append(f"Reranker: {meta['reranker']}")

        passages_formatted = []
        for idx, src in enumerate(sources, start=1):
            fname = src.get("filename", "unknown")
            chunk_id = src.get("chunk_id", idx - 1)
            content = (src.get("content") or "").strip()
            score_tags = []
            if src.get("rerank_score") is not None:
                score_tags.append(f"rerank={src['rerank_score']:.4f}")
            if src.get("hybrid_rrf_score") is not None:
                score_tags.append(f"rrf={src['hybrid_rrf_score']:.4f}")
            elif src.get("relevance_score") is not None:
                score_tags.append(f"sim={src['relevance_score']:.4f}")
            if src.get("hierarchy_level") == "parent":
                score_tags.append("expanded=parent")

            score_str = f" | {', '.join(score_tags)}" if score_tags else ""
            passages_formatted.append(
                f"[Passage {idx} | File: {fname} | Chunk #{chunk_id}{score_str}]\n{content}"
            )

        body = "\n\n---\n\n".join(passages_formatted) if passages_formatted else answer
        return " | ".join(header_parts) + "\n\n" + body
    except Exception as e:
        logger.error(f"Error querying document vector store: {e}", exc_info=True)
        return f"Error occurred while searching documents: {str(e)}"


def get_document_chunks(
    filename: str,
    limit: int = 6,
    offset: int = 0,
    config: Optional[RunnableConfig] = None,
) -> str:
    """Read sequential chunks of a specific document by filename (useful for summarizing or reading sections in order)."""
    from sqlalchemy import text
    from app.database import SessionLocal

    clean_filename = filename.strip()
    safe_limit = max(1, min(int(limit or 6), 20))
    safe_offset = max(0, int(offset or 0))

    logger.info(
        f"Agent is reading sequential chunks from '{clean_filename}' (limit={safe_limit}, offset={safe_offset})"
    )
    db = SessionLocal()
    try:
        sql_query = text(
            """
            SELECT
                e.document,
                e.cmetadata
            FROM langchain_pg_embedding e
            JOIN langchain_pg_collection c ON e.collection_id = c.uuid
            WHERE c.name = 'documents'
              AND (
                  e.cmetadata::jsonb ->> 'filename' = :filename
                  OR e.cmetadata::jsonb ->> 'unique_filename' = :filename
              )
            ORDER BY
                COALESCE(
                    (e.cmetadata::jsonb ->> 'parent_index')::int,
                    (e.cmetadata::jsonb ->> 'chunk_index')::int,
                    (e.cmetadata::jsonb ->> 'chunk_id')::int,
                    0
                ) ASC,
                COALESCE((e.cmetadata::jsonb ->> 'child_index')::int, 0) ASC
            LIMIT :fetch_limit OFFSET :offset
            """
        )
        rows = db.execute(
            sql_query,
            {
                "filename": clean_filename,
                "fetch_limit": safe_limit * 4,
                "offset": safe_offset,
            },
        ).fetchall()

        if not rows:
            return (
                f"No chunks found for filename '{clean_filename}' at offset {safe_offset}. "
                "Use `list_indexed_documents` to check the exact filename."
            )

        passages = []
        seen_parents = set()
        for row in rows:
            doc_text = row[0] or ""
            meta = row[1] if isinstance(row[1], dict) else {}
            parent_id = meta.get("parent_id")
            if parent_id:
                if parent_id in seen_parents:
                    continue
                seen_parents.add(parent_id)
                content = (meta.get("parent_content") or doc_text).strip()
                idx_label = meta.get("parent_index", meta.get("chunk_id", len(passages)))
            else:
                content = doc_text.strip()
                idx_label = meta.get("chunk_index", meta.get("chunk_id", len(passages)))

            passages.append(
                f"[File: {clean_filename} | Section/Chunk #{idx_label}]\n{content}"
            )
            if len(passages) >= safe_limit:
                break

        header = (
            f"Sequential passages from '{clean_filename}' "
            f"(showing {len(passages)} passage(s) starting from offset {safe_offset}):"
        )
        return header + "\n\n---\n\n".join([""] + passages)
    except Exception as e:
        logger.error(f"Error reading sequential chunks for '{clean_filename}': {e}", exc_info=True)
        return f"Error reading chunks for '{clean_filename}': {str(e)}"
    finally:
        db.close()


def get_agent_tools():
    """Build and return the SOTA Agentic RAG toolset."""
    list_docs_tool = StructuredTool.from_function(
        func=list_indexed_documents,
        name="list_indexed_documents",
        description=(
            "List all documents currently uploaded and indexed in the knowledge base, "
            "including their exact filenames, indexing status, and chunk counts. "
            "Call this tool when the user asks what files exist, wants a summary of uploaded files, "
            "or when you need the exact filename for filtering."
        ),
        args_schema=ListDocumentsInput,
    )

    search_docs_tool = StructuredTool.from_function(
        func=search_documents,
        name="search_documents",
        description=(
            "Search uploaded documents using the multi-stage SOTA pipeline "
            "(Hybrid Dense Vector + BM25 RRF Search -> Cross-Encoder Reranking -> Parent Context Expansion). "
            "Supports optional `filename_filter` and `top_k`. For complex multi-part questions, "
            "call this tool with focused sub-queries."
        ),
        args_schema=SearchDocumentsInput,
    )

    read_chunks_tool = StructuredTool.from_function(
        func=get_document_chunks,
        name="get_document_chunks",
        description=(
            "Read sequential passages from a specific document by its exact `filename` with pagination (`limit`, `offset`). "
            "Use this when summarizing an entire document, inspecting the beginning/introduction of a file, "
            "or reading contiguous sections after finding a relevant file."
        ),
        args_schema=GetDocumentChunksInput,
    )

    return [list_docs_tool, search_docs_tool, read_chunks_tool]
