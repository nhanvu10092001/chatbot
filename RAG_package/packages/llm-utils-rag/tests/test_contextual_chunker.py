import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock
from langchain_core.documents import Document
from llm_utils_rag.utils.chunking.contextual_chunker import ContextualChunkerWrapper

def test_contextual_chunker_sync_anthropic():
    mock_llm = MagicMock()
    mock_response = MagicMock()
    mock_response.content = "This chunk discusses the financial results of Acme Corp in Q4 2025."
    mock_llm.invoke.return_value = mock_response

    chunker = ContextualChunkerWrapper(
        llm=mock_llm,
        chunk_size=100,
        chunk_overlap=20,
        chunk_specific=True,
    )

    doc = Document(
        page_content="Acme Corporation reported strong revenue growth in the fourth quarter. Net income surged by 25 percent compared to last fiscal year.",
        metadata={"filename": "acme_q4.txt"}
    )

    chunks = chunker.split_documents([doc])
    assert len(chunks) > 0
    first_chunk = chunks[0]
    assert "[Context: This chunk discusses the financial results" in first_chunk.page_content
    assert first_chunk.metadata.get("raw_content") is not None
    assert first_chunk.metadata.get("contextual_retrieval") is True
    assert first_chunk.metadata.get("filename") == "acme_q4.txt"

def test_contextual_chunker_async_anthropic():
    async def _run():
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "Situated context for async chunk."
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)

        chunker = ContextualChunkerWrapper(
            llm=mock_llm,
            chunk_size=80,
            chunk_overlap=10,
            chunk_specific=True,
            concurrency=4,
        )

        doc = Document(
            page_content="Part 1: Background of the initiative. Part 2: Detailed architecture and microservices breakdown. Part 3: Deployment strategy.",
            metadata={"filename": "initiative.pdf"}
        )

        chunks = await chunker.asplit_documents([doc])
        assert len(chunks) > 0
        assert "[Context: Situated context for async chunk.]" in chunks[0].page_content
        assert chunks[0].metadata.get("has_context") is True

    asyncio.run(_run())
