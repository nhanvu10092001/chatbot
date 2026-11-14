from __future__ import annotations

import asyncio
from typing import Any, List, Optional, Sequence

try:
    from langchain.retrievers.document_compressors.base import BaseDocumentCompressor
except ImportError:
    try:
        from langchain_community.document_compressors.base import BaseDocumentCompressor
    except ImportError:
        try:
            from langchain_core.documents.compressor import BaseDocumentCompressor
        except ImportError:
            from pydantic import BaseModel
            class BaseDocumentCompressor(BaseModel):
                pass
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate
from pydantic import BaseModel, Field, PrivateAttr


class LLMListwiseRerankResult(BaseModel):
    """Structured ranking result containing candidate document indices ordered by relevance."""

    ranking: List[int] = Field(
        default_factory=list,
        description="List of candidate document indices (0-based integers) ranked from most relevant to least relevant.",
    )


class LLMListwiseRerankCompressor(BaseDocumentCompressor):
    """Listwise document compressor using LLM with structured output."""

    top_n: int = 3
    max_chars_per_doc: int = 1200
    prompt: Optional[PromptTemplate] = None

    _llm: Any = PrivateAttr()

    class Config:
        arbitrary_types_allowed = True

    def __init__(self, llm: Any, **data: Any):
        """llm must support .with_structured_output()."""
        default_prompt = PromptTemplate(
            template="""You are an expert ranking model. Rank the following candidate documents based on their relevance to the query, from most relevant to least relevant.

Query: {{ query }}

Documents:
{% for i, d in docs %}
[{{ i }}] {{ d }}
{% endfor %}""",
            input_variables=["query", "docs"],
            template_format="jinja2",
        )
        if "prompt" not in data or data["prompt"] is None:
            data["prompt"] = default_prompt

        super().__init__(**data)
        self._llm = llm

    def _sanitize_ranking(self, raw_ranking: Any, num_docs: int) -> List[int]:
        ranking = raw_ranking if isinstance(raw_ranking, list) else []
        seen = set()
        valid = [
            i
            for i in ranking
            if isinstance(i, int)
            and 0 <= i < num_docs
            and (i not in seen and not seen.add(i))
        ]
        for i in range(num_docs):
            if i not in seen:
                valid.append(i)
        return valid

    def _rank_indices(self, docs: Sequence[Document], query: str) -> List[int]:
        rendered = self.prompt.format(
            query=query,
            docs=[
                (i, d.page_content[: self.max_chars_per_doc])
                for i, d in enumerate(docs)
            ],
        )
        if not hasattr(self._llm, "with_structured_output"):
            raise NotImplementedError(
                f"LLM {type(self._llm).__name__} does not support .with_structured_output."
            )

        structured_llm = self._llm.with_structured_output(LLMListwiseRerankResult)
        res = structured_llm.invoke(rendered)

        raw_ranking = (
            getattr(res, "ranking", None)
            or (res.get("ranking") if isinstance(res, dict) else None)
        )
        return self._sanitize_ranking(raw_ranking, len(docs))

    async def _arank_indices(self, docs: Sequence[Document], query: str) -> List[int]:
        rendered = self.prompt.format(
            query=query,
            docs=[
                (i, d.page_content[: self.max_chars_per_doc])
                for i, d in enumerate(docs)
            ],
        )
        if not hasattr(self._llm, "with_structured_output"):
            raise NotImplementedError(
                f"LLM {type(self._llm).__name__} does not support .with_structured_output."
            )

        structured_llm = self._llm.with_structured_output(LLMListwiseRerankResult)
        if hasattr(structured_llm, "ainvoke"):
            res = await structured_llm.ainvoke(rendered)
        else:
            res = await asyncio.to_thread(structured_llm.invoke, rendered)

        raw_ranking = (
            getattr(res, "ranking", None)
            or (res.get("ranking") if isinstance(res, dict) else None)
        )
        return self._sanitize_ranking(raw_ranking, len(docs))

    def compress_documents(
        self, docs: Sequence[Document], query: str, **kwargs: Any
    ) -> List[Document]:
        if not docs:
            return []
        order = self._rank_indices(docs, query)
        ordered = [docs[i] for i in order]
        return ordered[: self.top_n]

    async def acompress_documents(
        self, docs: Sequence[Document], query: str, **kwargs: Any
    ) -> List[Document]:
        if not docs:
            return []
        order = await self._arank_indices(docs, query)
        ordered = [docs[i] for i in order]
        return ordered[: self.top_n]
