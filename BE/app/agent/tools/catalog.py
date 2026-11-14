"""Agent Tools Catalog & Unified Toolset Factory."""

import logging
import os
from typing import List, Optional
from langchain_core.tools import StructuredTool

from app.agent.tools.document_tools import (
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
from app.agent.tools.image_tools import (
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
from app.agent.tools.personal_tools import get_daily_agent_tools

logger = logging.getLogger("BE.agent.tools.catalog")


def get_local_agent_tools(enabled_tool_names: Optional[List[str]] = None) -> List[StructuredTool]:
    """Build and return the local in-process SOTA Agentic RAG + Multimodal Image Storage + Daily Agent toolset."""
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


def get_agent_tools(
    enabled_tool_names: Optional[List[str]] = None,
    use_mcp: Optional[bool] = None,
) -> List[StructuredTool]:
    """Build and return the Agent toolset, offloading execution to the MCP Server when enabled.

    If `enabled_tool_names` is provided (and does not contain '*'), filters returned tools to that whitelist.
    """
    from app.config import settings
    from app.agent.tools.mcp_client import wrap_tool_as_mcp_proxy

    local_tools = get_local_agent_tools(enabled_tool_names=enabled_tool_names)

    is_mcp_server_process = os.getenv("IS_MCP_SERVER", "").strip().lower() in ("1", "true", "yes")
    should_use_mcp = (
        use_mcp
        if use_mcp is not None
        else (getattr(settings, "mcp_tools_enabled", True) and not is_mcp_server_process)
    )

    if should_use_mcp:
        logger.debug(
            f"Wrapping {len(local_tools)} agent tools as async MCP Server proxies ({settings.mcp_server_url})"
        )
        # Keep `execute_python` bound to the local sandbox workspace so it shares the same
        # directory as the sandboxed built-in tools (`ls`, `read_file`, `write_file`, `edit_file`).
        return [
            t if t.name == "execute_python" else wrap_tool_as_mcp_proxy(t)
            for t in local_tools
        ]

    return local_tools


TOOLS_CATALOG = [
    # Category 1: Workspace Files & Vision RAG (UUIDv7)
    {
        "name": "list_indexed_documents",
        "label": "List Storage Files",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "List accessible UUIDv7 files, types, chunk counts, and image captions.",
        "default_enabled": True,
    },
    {
        "name": "search_documents",
        "label": "Hybrid RAG Search",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "5-stage Hybrid Dense + BM25 RRF + Cross-Encoder Reranking search.",
        "default_enabled": True,
    },
    {
        "name": "get_document_chunks",
        "label": "Sequential File Reader",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Read sequential sections and metadata of a specific UUIDv7 file.",
        "default_enabled": True,
    },
    {
        "name": "search_similar_images",
        "label": "CLIP Image-to-Image Search",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Find visually similar images using OpenCLIP ViT-L-14.",
        "default_enabled": True,
    },
    {
        "name": "search_images_by_text",
        "label": "CLIP Text-to-Image Search",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Cross-modal text-to-image search via OpenCLIP ViT-L-14.",
        "default_enabled": True,
    },
    {
        "name": "inspect_image",
        "label": "Vision Image Inspector",
        "category": "rag_storage",
        "category_label": "Workspace Files & Vision RAG",
        "description": "Analyze images, charts, diagrams, and OCR with Vision LLM.",
        "default_enabled": True,
    },
    # Category 2: Web Search & Media
    {
        "name": "search_web",
        "label": "Live Web Search",
        "category": "web_research",
        "category_label": "Web Search & Media",
        "description": "Search the live internet via Brave / Tavily / DuckDuckGo / Wikipedia.",
        "default_enabled": True,
    },
    {
        "name": "read_webpage",
        "label": "Webpage Markdown Reader",
        "category": "web_research",
        "category_label": "Web Search & Media",
        "description": "Extract clean full-text Markdown from any URL via Crawl4AI / Jina Reader.",
        "default_enabled": True,
    },
    {
        "name": "get_youtube_transcript",
        "label": "YouTube Transcript Extractor",
        "category": "web_research",
        "category_label": "Web Search & Media",
        "description": "Fetch captions, transcript, and metadata from YouTube videos.",
        "default_enabled": True,
    },
    # Category 3: Personal Memory & Daily Tasks
    {
        "name": "save_memory",
        "label": "Save Personal Memory",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Persist long-term user facts, preferences, and project context.",
        "default_enabled": True,
    },
    {
        "name": "search_memories",
        "label": "Recall User Memories",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Search and retrieve saved personal memories from PostgreSQL.",
        "default_enabled": True,
    },
    {
        "name": "delete_memory",
        "label": "Delete User Memory",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Delete outdated or incorrect user memories by UUIDv7 ID.",
        "default_enabled": True,
    },
    {
        "name": "manage_daily_tasks",
        "label": "Daily Task Manager",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Create, list, update, complete, or delete personal to-do tasks.",
        "default_enabled": True,
    },
    {
        "name": "generate_daily_briefing",
        "label": "Morning & Daily Briefing",
        "category": "memory_tasks",
        "category_label": "Memory & Daily Tasks",
        "description": "Compile time, live 3-day weather, tasks, and memories.",
        "default_enabled": True,
    },
    # Category 4: Analysis & Utilities
    {
        "name": "python_calculator",
        "label": "Python Math & Code Sandbox",
        "category": "utilities",
        "category_label": "Analysis & Utilities",
        "description": "Execute AST-validated Python math, statistics, and date logic.",
        "default_enabled": True,
    },
    {
        "name": "execute_python",
        "label": "Python Code Execution Sandbox",
        "category": "utilities",
        "category_label": "Analysis & Utilities",
        "description": "Run Python scripts and code inside the isolated sandbox workspace.",
        "default_enabled": True,
    },
    {
        "name": "get_weather",
        "label": "Live Weather & Forecast",
        "category": "utilities",
        "category_label": "Analysis & Utilities",
        "description": "Fetch live weather conditions and 3-day forecast for any city.",
        "default_enabled": True,
    },
    {
        "name": "get_current_time",
        "label": "World Clock & Timezone",
        "category": "utilities",
        "category_label": "Analysis & Utilities",
        "description": "Get exact ISO date, time, day of week, and week number.",
        "default_enabled": True,
    },
]


def get_tools_catalog() -> List[dict]:
    """Return the structured catalog of all 17 agent tools."""
    return [dict(item) for item in TOOLS_CATALOG]
