import pytest
from langchain_core.documents import Document
from llm_utils_rag.utils.chunking.late_chunker import LateChunkerWrapper

def test_late_chunker_spans_and_framing():
    chunker = LateChunkerWrapper(
        chunk_size=60,
        chunk_overlap=15,
        context_window=30,
        include_adjacent_framing=True,
    )

    text = (
        "The quick brown fox jumps over the lazy dog. "
        "Artificial intelligence is transforming retrieval augmented generation systems. "
        "Late chunking preserves contextual information across chunk boundaries."
    )
    doc = Document(page_content=text, metadata={"filename": "sample.txt"})

    chunks = chunker.split_documents([doc])
    assert len(chunks) > 1

    first = chunks[0]
    assert first.metadata.get("late_chunking") is True
    assert first.metadata.get("raw_content") is not None
    assert "span_start" in first.metadata
    assert "span_end" in first.metadata
    assert first.metadata["filename"] == "sample.txt"

    # Middle or later chunk should have preceding context
    second = chunks[1]
    assert "[Preceding:" in second.page_content or "[Succeeding:" in first.page_content
