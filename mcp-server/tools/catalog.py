"""Standalone MCP Tool Server Catalog — Registers all 17 Agent Tools in `mcp-server/`."""

from typing import List, Optional
from langchain_core.tools import StructuredTool

from tools.document_tools import (
    GetDocumentChunksInput,
    ListDocumentsInput,
    SearchDocumentsInput,
    get_document_chunks,
    get_document_chunks_async,
    list_indexed_documents,
    list_indexed_documents_async,
    search_documents,
    search_documents_async,
)
from tools.image_tools import (
    InspectImageInput,
    SearchImagesByTextInput,
    SearchSimilarImagesInput,
    inspect_image,
    inspect_image_async,
    search_images_by_text,
    search_images_by_text_async,
    search_similar_images,
    search_similar_images_async,
)
from tools.personal_tools import get_daily_agent_tools
from app.agent.tools.catalog import TOOLS_CATALOG


def get_mcp_server_tools(enabled_tool_names: Optional[List[str]] = None) -> List[StructuredTool]:
    """Build and return the 17 executable StructuredTools hosted inside `mcp-server/`."""
    list_docs_tool = StructuredTool.from_function(
        func=list_indexed_documents,
        coroutine=list_indexed_documents_async,
        name="list_indexed_documents",
        description=(
            "List all files (documents, images, code, spreadsheets, presentations) in the unified storage, "
            "including their UUIDv7 `file_id`, filename, file_type, indexing status, chunk count, and image captions. "
            "Always call this tool when you need to find the UUIDv7 `file_id` of a file."
        ),
        args_schema=ListDocumentsInput,
    )

    search_docs_tool = StructuredTool.from_function(
        func=search_documents,
        coroutine=search_documents_async,
        name="search_documents",
        description=(
            "Search across all active files in the conversation turn (documents, code, spreadsheets, slides, and image captions/OCR) "
            "using the multi-stage SOTA pipeline (Hybrid Dense Vector + BM25 RRF -> Cross-Encoder Reranking -> Parent Context Expansion). "
            "Automatically scopes to all active files in the turn without needing file identifiers."
        ),
        args_schema=SearchDocumentsInput,
    )

    read_chunks_tool = StructuredTool.from_function(
        func=get_document_chunks,
        coroutine=get_document_chunks_async,
        name="get_document_chunks",
        description=(
            "Read sequential passages or extracted metadata of a specific file by its exact UUIDv7 `file_id` "
            "with pagination (`limit`, `offset`). For image files, also returns the full auto-caption, OCR text, and EXIF metadata."
        ),
        args_schema=GetDocumentChunksInput,
    )

    similar_images_tool = StructuredTool.from_function(
        func=search_similar_images,
        coroutine=search_similar_images_async,
        name="search_similar_images",
        description=(
            "Find visually similar images in storage using OpenCLIP ViT-L-14 embeddings. "
            "Pass either a storage image's UUIDv7 `file_id` or a chat-uploaded image's `chat-temp/...` MinIO key."
        ),
        args_schema=SearchSimilarImagesInput,
    )

    search_images_text_tool = StructuredTool.from_function(
        func=search_images_by_text,
        coroutine=search_images_by_text_async,
        name="search_images_by_text",
        description=(
            "Search for images in storage by visual description using OpenCLIP ViT-L-14 cross-modal text-to-image embeddings."
        ),
        args_schema=SearchImagesByTextInput,
    )

    inspect_image_tool = StructuredTool.from_function(
        func=inspect_image,
        coroutine=inspect_image_async,
        name="inspect_image",
        description=(
            "Directly read and analyze an image (by UUIDv7 `file_id` or `chat-temp/...` key) using the Vision LLM "
            "to answer detailed visual questions about objects, diagrams, charts, or embedded text."
        ),
        args_schema=InspectImageInput,
    )

    storage_tools = [
        list_docs_tool,
        search_docs_tool,
        read_chunks_tool,
        similar_images_tool,
        search_images_text_tool,
        inspect_image_tool,
    ]
    daily_tools = get_daily_agent_tools()
    all_tools = storage_tools + daily_tools

    if enabled_tool_names is not None and "*" not in enabled_tool_names:
        allowed_set = {str(t).strip() for t in enabled_tool_names if str(t).strip()}
        return [t for t in all_tools if t.name in allowed_set]

    return all_tools


__all__ = ["TOOLS_CATALOG", "get_mcp_server_tools"]
