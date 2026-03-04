"""Factory for creating advanced retriever instances for RAG applications."""

from typing import Any, Dict, Optional

from langchain_core.language_models import BaseLanguageModel
from langchain_core.vectorstores import VectorStore
from langchain_core.vectorstores.base import VectorStoreRetriever
from llm_utils_llm import OllamaListwiseRerankCompressor


class RetrieverFactory:
    """Factory for creating advanced retriever instances for RAG applications."""

    _providers = {}

    @classmethod
    def register_provider(cls, name: str, factory_func):
        """Register a new retriever provider factory function."""
        cls._providers[name.lower()] = factory_func

    @classmethod
    def create_retriever(
        cls,
        config: Dict[str, Any],
        vectorstore: VectorStore,
        llm: BaseLanguageModel,
        metadata: dict = {},
        **kwargs: Any,
    ) -> VectorStoreRetriever:
        """Create a retriever instance based on configuration."""
        provider = config.get("provider", "vector_store_retriever").lower()
        provider_config = config.get(provider, {}).copy()

        if provider not in cls._providers:
            # Try to import common providers
            cls._try_register_common_providers()

        if provider not in cls._providers:
            raise ValueError(f"Unsupported retriever provider: {provider}")

        search_kwargs = {**provider_config.pop("search_kwargs", {}), "filter": metadata}
        if "filename" in search_kwargs.get("filter", {}):
            search_kwargs.update(
                {
                    "k": 100  # Large k to ensure filename filtering works effectively
                }
            )
        search_type = provider_config.pop("search_type", "similarity")

        # Pass common arguments and provider-specific config as kwargs
        return cls._providers[provider](
            llm=llm,
            vectorstore=vectorstore,
            cfg=provider_config,
            search_kwargs=search_kwargs,
            search_type=search_type,
            **kwargs,
        )

    @classmethod
    def combined_retriever(
        cls,
        retrievers: list[VectorStoreRetriever],
    ):
        from langchain.retrievers import EnsembleRetriever

        weights = [1 / len(retrievers)] * len(retrievers)
        return EnsembleRetriever(retrievers=retrievers, weights=weights)

    @classmethod
    def _try_register_common_providers(cls) -> VectorStoreRetriever:
        """Register common retriever providers."""

        # Try Hypothetical Retriever
        try:
            from langchain.chains import HypotheticalDocumentEmbedder

            def create_hypothetical(
                llm: Optional[BaseLanguageModel] = None,
                embeddings: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ):
                # Get embeddings from vectorstore if not provided
                base_embeddings = embeddings if embeddings else vectorstore.embeddings
                hyde_embedding_function = HypotheticalDocumentEmbedder.from_llm(
                    llm=llm, base_embeddings=base_embeddings, prompt_key="web_search"
                )
                _retriever: VectorStoreRetriever = vectorstore.as_retriever(
                    embedding_function=hyde_embedding_function,
                    **cfg,
                    **kwargs,
                )
                return _retriever

            cls.register_provider("hypothetical", create_hypothetical)

        except ImportError:
            pass

        # Try Multi Query Retriever
        try:
            from langchain.retrievers.multi_query import MultiQueryRetriever

            def create_multi_query_retriever(
                llm: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> MultiQueryRetriever:
                _retriever: MultiQueryRetriever = MultiQueryRetriever.from_llm(
                    llm=llm,
                    retriever=vectorstore.as_retriever(**kwargs, **cfg),
                )
                return _retriever

            cls.register_provider("multi_query_retriever", create_multi_query_retriever)

        except ImportError:
            pass

        # Try Vector Store Retriever
        try:

            def create_vector_store_retriever(
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> VectorStoreRetriever:
                _retriever: VectorStoreRetriever = vectorstore.as_retriever(
                    **kwargs, **cfg
                )
                return _retriever

            cls.register_provider(
                "vector_store_retriever", create_vector_store_retriever
            )

        except ImportError:
            pass

        # Try Contextual Compression Retriever - default
        try:
            from langchain.retrievers import ContextualCompressionRetriever
            from langchain.retrievers.document_compressors import LLMChainExtractor

            def create_contextual_compression_retriever(
                llm: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> ContextualCompressionRetriever:
                compressor = LLMChainExtractor.from_llm(llm)
                _retriever = ContextualCompressionRetriever(
                    base_compressor=compressor,
                    base_retriever=vectorstore.as_retriever(**kwargs, **cfg),
                )
                return _retriever

            cls.register_provider(
                "contextual_compression_retriever",
                create_contextual_compression_retriever,
            )

        except ImportError:
            pass

        # Try Contextual Compression Retriever - LLMChainFilter
        try:
            from langchain.retrievers import ContextualCompressionRetriever
            from langchain.retrievers.document_compressors import LLMChainFilter

            def create_contextual_compression_retriever_LLMChainFilter(
                llm: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> ContextualCompressionRetriever:
                compressor = LLMChainFilter.from_llm(llm)
                _retriever = ContextualCompressionRetriever(
                    base_compressor=compressor,
                    base_retriever=vectorstore.as_retriever(**kwargs, **cfg),
                )
                return _retriever

            cls.register_provider(
                "contextual_compression_retriever_LLMChainFilter",
                create_contextual_compression_retriever_LLMChainFilter,
            )

        except ImportError:
            pass

        # Try Contextual Compression Retriever - ReRanking
        try:
            from langchain.retrievers import ContextualCompressionRetriever

            def create_contextual_compression_retriever_ReRanking(
                llm: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> ContextualCompressionRetriever:
                compressor = OllamaListwiseRerankCompressor(llm=llm, top_n=1)
                _retriever = ContextualCompressionRetriever(
                    base_compressor=compressor,
                    base_retriever=vectorstore.as_retriever(**kwargs, **cfg),
                )
                return _retriever

            cls.register_provider(
                "contextual_compression_retriever_ReRanking",
                create_contextual_compression_retriever_ReRanking,
            )

        except ImportError:
            pass

        # Try WebSearch Retriever - needs GOOGLE_API_KEY and GOOGLE_CSE_ID
        try:
            from langchain.retrievers import ContextualCompressionRetriever
            from langchain.retrievers.document_compressors import LLMChainFilter
            from langchain_community.retrievers.web_research import WebResearchRetriever
            from langchain_community.utilities import GoogleSearchAPIWrapper
            from langchain_text_splitters import RecursiveCharacterTextSplitter

            md_splitter = RecursiveCharacterTextSplitter(
                chunk_size=400,
                chunk_overlap=40,
                separators=[
                    "\n#### ",
                    "\n### ",
                    "\n## ",
                    "\n# ",
                    "\n- ",
                    "\n* ",
                    "\n\n",
                    "\n",
                    " ",
                    "",
                ],
            )

            def create_contextual_compression_retriever_Google_Search(
                llm: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> ContextualCompressionRetriever:
                search = GoogleSearchAPIWrapper()
                _retriever: WebResearchRetriever = WebResearchRetriever.from_llm(
                    vectorstore=vectorstore,
                    llm=llm,
                    search=search,
                    num_search_results=2,
                    text_splitter=md_splitter,
                    allow_dangerous_requests=True,
                )
                _retriever = ContextualCompressionRetriever(
                    base_retriever=_retriever,
                    base_compressor=LLMChainFilter.from_llm(llm),
                    **kwargs,
                )

                return _retriever

            cls.register_provider(
                "contextual_compression_retriever_Google_Search",
                create_contextual_compression_retriever_Google_Search,
            )

        except ImportError:
            pass

        # Try Ensemble retriever
        try:
            from langchain.retrievers import EnsembleRetriever

            def create_ensemble_retriever(
                llm: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> EnsembleRetriever:
                retrievers = []
                configs = cfg.get("retriever_configs", [])
                weights = cfg.get("weights", [])

                for config in configs:
                    retriever = cls.create_retriever(
                        llm=llm,
                        vectorstore=vectorstore,
                        config=config,
                        metadata=kwargs.get("search_kwargs", {}).get("filter", {}),
                    )
                    retrievers.append(retriever)
                return EnsembleRetriever(retrievers=retrievers, weights=weights)

            cls.register_provider("ensemble", create_ensemble_retriever)
        except ImportError:
            pass

        try:
            from langchain.chains.query_constructor.base import AttributeInfo
            from langchain.retrievers.self_query.base import SelfQueryRetriever

            def create_self_query_retriever(
                llm: Optional[BaseLanguageModel] = None,
                vectorstore: Optional[VectorStore] = None,
                cfg: Optional[Dict[str, Any]] = {},
                **kwargs,
            ) -> SelfQueryRetriever:

                # Get metadata field info and document content description
                metadata_field_info = cfg.get("metadata_field_info", [])
                document_content_description = cfg.get(
                    "document_content_description", "Document content"
                )

                # Convert dict metadata_field_info to AttributeInfo objects if needed
                if metadata_field_info and isinstance(metadata_field_info[0], dict):
                    attribute_info = []
                    for field in metadata_field_info:
                        attribute_info.append(
                            AttributeInfo(
                                name=field["name"],
                                description=field["description"],
                                type=field["type"],
                            )
                        )
                    metadata_field_info = attribute_info

                # Add verbose and enable_limit for better debugging and control
                retriever_kwargs = {
                    "verbose": True,
                    "enable_limit": True,
                    **kwargs
                }
                
                try:
                    _retriever = SelfQueryRetriever.from_llm(
                        llm=llm,
                        vectorstore=vectorstore,
                        document_contents=document_content_description,
                        metadata_field_info=metadata_field_info,
                        **retriever_kwargs,
                    )
                    return _retriever
                except Exception as e:
                    print(f"Warning: SelfQueryRetriever creation failed: {e}")
                    print("Falling back to basic vector store retriever...")
                    # Fallback to basic vector store retriever
                    return vectorstore.as_retriever(**retriever_kwargs)

            cls.register_provider("self_query_retriever", create_self_query_retriever)

        except ImportError:
            pass
