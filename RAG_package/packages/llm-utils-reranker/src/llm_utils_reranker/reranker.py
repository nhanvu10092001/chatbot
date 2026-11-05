"""Reranking module for RAG and Graph RAG pipelines.

Provides a pluggable reranking layer supporting FlashRank, CrossEncoder, and LLM-based strategies.
Each reranker supports both async (rerank) and sync (rerank_sync) execution paths.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from langchain_core.documents import Document
from pydantic import BaseModel, Field

from .mmr import apply_mmr_to_documents, aapply_mmr_to_documents

logger = logging.getLogger(__name__)


class LLMRerankResult(BaseModel):
    ranking: List[int] = Field(
        default_factory=list,
        description="List of candidate document indices (integers) ranked from most to least relevant"
    )


# ── Base Interface ───────────────────────────────────────────────────────────


class BaseReranker(ABC):
    """Abstract base class for document rerankers."""

    def __init__(
        self,
        embeddings: Any = None,
        mmr_enabled: bool = False,
        mmr_lambda: float = 0.7,
        **kwargs: Any,
    ):
        self.embeddings = embeddings
        self.mmr_enabled = mmr_enabled
        self.mmr_lambda = mmr_lambda

    @abstractmethod
    async def rerank(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        """Rerank documents asynchronously by relevance to query, returning top_k."""
        ...

    @abstractmethod
    def rerank_sync(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        """Rerank documents synchronously by relevance to query, returning top_k."""
        ...

    def _deduplicate(self, documents: List[Document]) -> List[Document]:
        """Remove duplicate documents based on page_content."""
        seen = set()
        unique = []
        for doc in documents:
            content_hash = hash(doc.page_content.strip())
            if content_hash not in seen:
                seen.add(content_hash)
                unique.append(doc)
        return unique


# ── FlashRank Reranker ───────────────────────────────────────────────────────


class FlashRankReranker(BaseReranker):
    """Lightweight reranker using FlashRank (no GPU required, ~30ms/query)."""

    _RANKER_CACHE: Dict[str, Any] = {}

    def __init__(
        self,
        model_name: str = "ms-marco-MiniLM-L-12-v2",
        embeddings: Any = None,
        mmr_enabled: bool = False,
        mmr_lambda: float = 0.7,
        **kwargs,
    ):
        super().__init__(
            embeddings=embeddings,
            mmr_enabled=mmr_enabled,
            mmr_lambda=mmr_lambda,
            **kwargs,
        )
        self.model_name = model_name
        self._ranker = None

    def _get_ranker(self):
        if self._ranker is None:
            if self.model_name not in self._RANKER_CACHE:
                from flashrank import Ranker
                self._RANKER_CACHE[self.model_name] = Ranker(model_name=self.model_name)
            self._ranker = self._RANKER_CACHE[self.model_name]
        return self._ranker

    def _score_documents_sync(
        self, query: str, documents: List[Document], top_k: int
    ) -> Optional[List[Document]]:
        """Score and sort documents synchronously using FlashRank (without MMR)."""
        try:
            from flashrank import RerankRequest

            ranker = self._get_ranker()

            passages = [
                {"id": i, "text": doc.page_content, "meta": doc.metadata}
                for i, doc in enumerate(documents)
            ]

            request = RerankRequest(query=query, passages=passages)
            results = ranker.rerank(request)

            reranked = []
            for result in results:
                idx = result["id"]
                doc = documents[idx]
                doc.metadata["rerank_score"] = result["score"]
                doc.metadata["rerank_provider"] = "flashrank"
                reranked.append(doc)

            logger.info(
                f"FlashRank reranked {len(documents)} → {len(reranked[:top_k])} docs "
                f"(scores: {[round(r['score'], 3) for r in results[:top_k]]})"
            )
            return reranked
        except ImportError:
            logger.warning("flashrank not installed, returning docs without reranking")
            return None
        except Exception as e:
            logger.error(f"FlashRank reranking failed: {e}")
            return None

    def _perform_rerank(self, query: str, documents: List[Document], top_k: int) -> List[Document]:
        if not documents:
            return []

        documents = self._deduplicate(documents)
        if len(documents) <= 1:
            return documents[:top_k]

        reranked = self._score_documents_sync(query, documents, top_k)
        if reranked is None:
            return documents[:top_k]

        if self.mmr_enabled and self.embeddings is not None and len(reranked) > 1:
            return apply_mmr_to_documents(
                documents=reranked,
                embeddings=self.embeddings,
                top_k=top_k,
                lambda_mult=self.mmr_lambda,
            )

        return reranked[:top_k]

    async def rerank(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        if not documents:
            return []

        documents = self._deduplicate(documents)
        if len(documents) <= 1:
            return documents[:top_k]

        reranked = await asyncio.to_thread(
            self._score_documents_sync, query, documents, top_k
        )
        if reranked is None:
            return documents[:top_k]

        if self.mmr_enabled and self.embeddings is not None and len(reranked) > 1:
            return await aapply_mmr_to_documents(
                documents=reranked,
                embeddings=self.embeddings,
                top_k=top_k,
                lambda_mult=self.mmr_lambda,
            )

        return reranked[:top_k]

    def rerank_sync(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        return self._perform_rerank(query, documents, top_k)


# ── Cross-Encoder Reranker ───────────────────────────────────────────────────


class CrossEncoderReranker(BaseReranker):
    """High-quality reranker using HuggingFace CrossEncoder models."""

    _MODEL_CACHE: Dict[str, Any] = {}

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        embeddings: Any = None,
        mmr_enabled: bool = False,
        mmr_lambda: float = 0.7,
        **kwargs,
    ):
        super().__init__(
            embeddings=embeddings,
            mmr_enabled=mmr_enabled,
            mmr_lambda=mmr_lambda,
            **kwargs,
        )
        self.model_name = model_name
        self._model = None

    def _get_model(self):
        if self._model is None:
            if self.model_name not in self._MODEL_CACHE:
                from sentence_transformers import CrossEncoder
                self._MODEL_CACHE[self.model_name] = CrossEncoder(self.model_name)
            self._model = self._MODEL_CACHE[self.model_name]
        return self._model

    def _score_documents_sync(
        self, query: str, documents: List[Document], top_k: int
    ) -> Optional[List[Document]]:
        """Score and sort documents synchronously using CrossEncoder (without MMR)."""
        try:
            model = self._get_model()

            pairs = [[query, doc.page_content] for doc in documents]
            scores = model.predict(pairs)

            scored_docs = list(zip(documents, scores))
            scored_docs.sort(key=lambda x: x[1], reverse=True)

            reranked = []
            for doc, score in scored_docs:
                doc.metadata["rerank_score"] = float(score)
                doc.metadata["rerank_provider"] = "cross_encoder"
                reranked.append(doc)

            logger.info(
                f"CrossEncoder reranked {len(documents)} → {len(reranked[:top_k])} docs "
                f"(top score: {round(scored_docs[0][1], 3) if scored_docs else 0.0})"
            )
            return reranked
        except ImportError:
            logger.warning("sentence-transformers not installed, returning docs without reranking")
            return None
        except Exception as e:
            logger.error(f"CrossEncoder reranking failed: {e}")
            return None

    def _perform_rerank(self, query: str, documents: List[Document], top_k: int) -> List[Document]:
        if not documents:
            return []

        documents = self._deduplicate(documents)
        if len(documents) <= 1:
            return documents[:top_k]

        reranked = self._score_documents_sync(query, documents, top_k)
        if reranked is None:
            return documents[:top_k]

        if self.mmr_enabled and self.embeddings is not None and len(reranked) > 1:
            return apply_mmr_to_documents(
                documents=reranked,
                embeddings=self.embeddings,
                top_k=top_k,
                lambda_mult=self.mmr_lambda,
            )

        return reranked[:top_k]

    async def rerank(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        if not documents:
            return []

        documents = self._deduplicate(documents)
        if len(documents) <= 1:
            return documents[:top_k]

        reranked = await asyncio.to_thread(
            self._score_documents_sync, query, documents, top_k
        )
        if reranked is None:
            return documents[:top_k]

        if self.mmr_enabled and self.embeddings is not None and len(reranked) > 1:
            return await aapply_mmr_to_documents(
                documents=reranked,
                embeddings=self.embeddings,
                top_k=top_k,
                lambda_mult=self.mmr_lambda,
            )

        return reranked[:top_k]

    def rerank_sync(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        return self._perform_rerank(query, documents, top_k)


# ── LLM Reranker ─────────────────────────────────────────────────────────────


class LLMReranker(BaseReranker):
    """Reranker using any standard LangChain LLM (GPT, Claude, etc.)."""

    def __init__(
        self,
        llm: Any,
        max_chars_per_doc: int = 1200,
        embeddings: Any = None,
        mmr_enabled: bool = False,
        mmr_lambda: float = 0.7,
        **kwargs,
    ):
        super().__init__(
            embeddings=embeddings,
            mmr_enabled=mmr_enabled,
            mmr_lambda=mmr_lambda,
            **kwargs,
        )
        self.llm = llm
        self.max_chars_per_doc = max_chars_per_doc

    def _build_prompt(self, query: str, documents: List[Document]) -> str:
        doc_list_str = ""
        for i, doc in enumerate(documents):
            truncated_content = doc.page_content[: self.max_chars_per_doc]
            doc_list_str += f"----- Document [{i}] -----\n{truncated_content}\n\n"

        return f"""You are an advanced information retrieval assistant. Your task is to rank the following candidate documents based on their relevance to the user's query.

Query: {query}

Candidates:
{doc_list_str}
Task: Evaluate the candidates. Rank them from most relevant to least relevant.
Response format: Return ONLY a JSON object containing a "ranking" key, which points to a list of document indices (integers) in order of decreasing relevance.
Do not include any thinking tags, preambles, or markdown format blocks. Just return the JSON object.

Example Output:
{{
  "ranking": [2, 0, 1]
}}
"""

    def _parse_ranking(self, raw: str, num_docs: int) -> List[int]:
        """Parse ranking indices from LLM response."""
        try:
            data = json.loads(raw)
            ranking = data.get("ranking", [])
        except json.JSONDecodeError:
            import re
            match = re.search(r"\{[^}]*\"ranking\"\s*:\s*\[([^\]]*)\][^}]*\}", raw)
            if match:
                try:
                    data = json.loads(match.group(0))
                    ranking = data.get("ranking", [])
                except json.JSONDecodeError:
                    ranking = []
            else:
                ranking = []

        seen = set()
        valid = []
        for i in ranking:
            if isinstance(i, int) and 0 <= i < num_docs and i not in seen:
                seen.add(i)
                valid.append(i)

        # Append missing indices to preserve safety
        for i in range(num_docs):
            if i not in seen:
                valid.append(i)

        return valid

    async def rerank(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        if not documents:
            return []

        documents = self._deduplicate(documents)
        if len(documents) <= 1:
            return documents[:top_k]

        try:
            prompt = self._build_prompt(query, documents)
            ranking = None
            if hasattr(self.llm, "with_structured_output"):
                try:
                    structured_llm = self.llm.with_structured_output(LLMRerankResult)
                    res = await structured_llm.ainvoke(prompt)
                    raw_ranking = getattr(res, "ranking", None) or (res.get("ranking") if isinstance(res, dict) else None)
                    if raw_ranking is not None:
                        ranking = self._parse_ranking(json.dumps({"ranking": raw_ranking}), len(documents))
                except Exception as e:
                    logger.warning(f"Structured output LLM reranking failed: {e}, falling back to text parsing.")

            if ranking is None:
                res = await self.llm.ainvoke(prompt)
                raw_text = res.content if hasattr(res, "content") else str(res)
                import re
                raw_text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL)
                raw_text = re.sub(r"```json|```", "", raw_text).strip()
                ranking = self._parse_ranking(raw_text, len(documents))

            reranked = []
            for position, idx in enumerate(ranking):
                doc = documents[idx]
                doc.metadata["rerank_score"] = float(1.0 - (position / max(len(ranking), 1)))
                doc.metadata["rerank_provider"] = "llm"
                reranked.append(doc)

            if self.mmr_enabled and self.embeddings is not None and len(reranked) > 1:
                return await aapply_mmr_to_documents(
                    documents=reranked,
                    embeddings=self.embeddings,
                    top_k=top_k,
                    lambda_mult=self.mmr_lambda,
                )

            logger.info(f"LLM reranked {len(documents)} → {len(reranked[:top_k])} docs.")
            return reranked[:top_k]

        except Exception as e:
            logger.error(f"LLM reranking failed: {e}")
            return documents[:top_k]

    def rerank_sync(
        self, query: str, documents: List[Document], top_k: int = 5
    ) -> List[Document]:
        if not documents:
            return []

        documents = self._deduplicate(documents)
        if len(documents) <= 1:
            return documents[:top_k]

        try:
            prompt = self._build_prompt(query, documents)
            ranking = None
            if hasattr(self.llm, "with_structured_output"):
                try:
                    structured_llm = self.llm.with_structured_output(LLMRerankResult)
                    res = structured_llm.invoke(prompt)
                    raw_ranking = getattr(res, "ranking", None) or (res.get("ranking") if isinstance(res, dict) else None)
                    if raw_ranking is not None:
                        ranking = self._parse_ranking(json.dumps({"ranking": raw_ranking}), len(documents))
                except Exception as e:
                    logger.warning(f"Structured output LLM sync reranking failed: {e}, falling back to text parsing.")

            if ranking is None:
                res = self.llm.invoke(prompt)
                raw_text = res.content if hasattr(res, "content") else str(res)
                import re
                raw_text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL)
                raw_text = re.sub(r"```json|```", "", raw_text).strip()
                ranking = self._parse_ranking(raw_text, len(documents))

            reranked = []
            for position, idx in enumerate(ranking):
                doc = documents[idx]
                doc.metadata["rerank_score"] = float(1.0 - (position / max(len(ranking), 1)))
                doc.metadata["rerank_provider"] = "llm"
                reranked.append(doc)

            if self.mmr_enabled and self.embeddings is not None and len(reranked) > 1:
                return apply_mmr_to_documents(
                    documents=reranked,
                    embeddings=self.embeddings,
                    top_k=top_k,
                    lambda_mult=self.mmr_lambda,
                )

            logger.info(f"LLM sync reranked {len(documents)} → {len(reranked[:top_k])} docs.")
            return reranked[:top_k]

        except Exception as e:
            logger.error(f"LLM sync reranking failed: {e}")
            return documents[:top_k]


# ── Factory ──────────────────────────────────────────────────────────────────


class RerankerFactory:
    """Factory for creating reranker instances from config."""

    _registry: Dict[str, type] = {
        "flashrank": FlashRankReranker,
        "cross_encoder": CrossEncoderReranker,
        "llm": LLMReranker,
    }

    @classmethod
    def create_reranker(
        cls,
        config: Dict[str, Any],
        llm: Any = None,
        embeddings: Any = None,
    ) -> Optional[BaseReranker]:
        """Create a reranker from config dict.

        Args:
            config: The config dict (reads `reranking` section).
            llm: LLM instance for LLM-based reranker.
            embeddings: Optional embeddings model for MMR post-reranking diversity.

        Returns:
            BaseReranker instance, or None if reranking is disabled.
        """
        rerank_config = config.get("reranking", {})

        if not rerank_config.get("enabled", False):
            return None

        provider = rerank_config.get("provider", "flashrank").lower()
        provider_config = rerank_config.get(provider, {}).copy()

        mmr_config = rerank_config.get("mmr", {})
        mmr_enabled = mmr_config.get("enabled", False)
        mmr_lambda = float(mmr_config.get("lambda_mult", 0.7))

        if provider not in cls._registry:
            logger.warning(f"Unknown reranker provider '{provider}', using flashrank")
            provider = "flashrank"
            provider_config = rerank_config.get(provider, {}).copy()

        reranker_cls = cls._registry[provider]

        common_kwargs = {
            "embeddings": embeddings,
            "mmr_enabled": mmr_enabled,
            "mmr_lambda": mmr_lambda,
        }

        if provider == "llm":
            return reranker_cls(llm=llm, **common_kwargs, **provider_config)

        return reranker_cls(**common_kwargs, **provider_config)

    # Backward compat aliases
    @classmethod
    def create(
        cls,
        config: Dict[str, Any],
        llm: Any = None,
        embeddings: Any = None,
    ) -> Optional[BaseReranker]:
        return cls.create_reranker(config, llm=llm, embeddings=embeddings)

    @classmethod
    def register(cls, name: str, reranker_cls: type):
        cls._registry[name.lower()] = reranker_cls


async def rerank_documents(
    query: str,
    documents: List[Document],
    config: Dict[str, Any],
    llm: Any = None,
    top_k: Optional[int] = None,
    embeddings: Any = None,
) -> List[Document]:
    """Convenience function to rerank documents asynchronously using config."""
    reranker = RerankerFactory.create_reranker(config, llm=llm, embeddings=embeddings)
    if reranker is None:
        return documents

    rerank_config = config.get("reranking", {})
    k = top_k or rerank_config.get("top_k", 5)

    t0 = time.perf_counter()
    result = await reranker.rerank(query, documents, top_k=k)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    logger.info(f"Reranking completed in {elapsed_ms}ms: {len(documents)} → {len(result)} docs")
    return result


def rerank_documents_sync(
    query: str,
    documents: List[Document],
    config: Dict[str, Any],
    llm: Any = None,
    top_k: Optional[int] = None,
    embeddings: Any = None,
) -> List[Document]:
    """Convenience function to rerank documents synchronously using config."""
    reranker = RerankerFactory.create_reranker(config, llm=llm, embeddings=embeddings)
    if reranker is None:
        return documents

    rerank_config = config.get("reranking", {})
    k = top_k or rerank_config.get("top_k", 5)

    t0 = time.perf_counter()
    result = reranker.rerank_sync(query, documents, top_k=k)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    logger.info(f"Sync reranking completed in {elapsed_ms}ms: {len(documents)} → {len(result)} docs")
    return result
