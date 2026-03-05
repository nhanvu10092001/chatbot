"""Simplified RAG plugin using LangChain native patterns and existing factories."""

import os
from importlib import metadata
from typing import Any, Dict, List, Optional, Union

import psycopg2
from langchain_community.document_loaders import TextLoader
from langchain_core.documents import Document
from langchain_core.language_models import BaseLanguageModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from langchain_text_splitters import RecursiveCharacterTextSplitter
from llm_utils_core import TaskPlugin
from llm_utils_llm import EmbeddingsFactory, LLMFactory
from llm_utils_rag.utils.models import File
from llm_utils_vector import VectorStoreManager as VectorStoreFactory
from llm_utils_vector.config import QdrantConfig
from psycopg2 import sql

from ..factories import ChunkerFactory, RetrieverFactory
from ..utils import (
    create_semantic_rag_chain,
    extract_file_content_async,
    extract_text_from_file,
    is_supported_file,
)


class RAGPlugin(TaskPlugin):
    """RAG plugin with proper synchronous and asynchronous execution paths."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize RAG plugin with configuration."""
        self.config = config or {}

        # Initialize semantic chunking configuration
        self._semantic_chunker = None

    def name(self) -> str:
        """Return the plugin name."""
        return "rag"

    def run(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute RAG task synchronously using LangChain's synchronous methods."""
        action = context.pop("action", "query")

        try:
            if action == "index":
                return self._index_documents_sync(context)
            elif action == "query":
                return self._query_documents_sync(context)
            elif action == "delete":
                return self._delete_vectors_sync(context)
            else:
                raise ValueError(f"Unknown action: {action}")
        except Exception as e:
            return {"status": "error", "error": str(e), "error_type": type(e).__name__}

    async def arun(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute RAG task asynchronously using LangChain's asynchronous methods."""
        action = context.pop("action", "query")

        try:
            if action == "index":
                return await self._index_documents_async(context)
            elif action == "query":
                return await self._query_documents_async(context)
            elif action == "delete":
                return await self._delete_vectors_async(context)
            else:
                raise ValueError(f"Unknown action: {action}")
        except Exception as e:
            return {"status": "error", "error": str(e), "error_type": type(e).__name__}

    def _index_documents_sync(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Index documents using File object with semantic chunking support."""

        # Handle File dataclass object
        file_obj = context.get("context")
        if not is_supported_file(file_obj):
            raise ValueError(f"File type not supported: {file_obj.documents_name}")

        try:
            content_string, file_metadata = extract_text_from_file(file_obj)
            metadata = file_obj.metadata if hasattr(file_obj, "metadata") else {}
            collection_name = file_obj.collection_name
            filename = file_obj.documents_name or "unknown"
        except Exception as e:
            raise ValueError(f"Error extracting content from File object: {str(e)}")

        # Create embeddings using existing factory (needed for semantic chunking)
        embeddings_config = self.config.get("embeddings", {})
        embeddings = EmbeddingsFactory.create_embeddings(embeddings_config)

        # Create document from extracted content

        documents = [Document(page_content=content_string, metadata=metadata)]

        # Create LLM for chunking if semantic chunking is enabled

        llm_config = self.config.get("llm", {})
        llm = LLMFactory.create_llm(llm_config)

        # Use semantic or traditional chunking based on configuration
        texts = self._chunk_documents(documents, embeddings, llm=llm)

        # Add filename metadata to chunks
        for text in texts:
            if not text.metadata:
                text.metadata = {}
            text.metadata.update({"filename": filename})

        # Get vector store provider
        vector_provider = context.get("vector_provider") or self.config.get(
            "vector_store", {}
        ).get("provider", "qdrant")

        # Step 1: Create empty vector store with config
        vectorstore = VectorStoreFactory.create_vectorstore_with_config(
            provider=vector_provider,
            embeddings=embeddings,
            collection_name=collection_name,
            config=self.config,
        )

        # Step 2: Add documents to vector store (indexing step) and get UUIDs
        uuids = VectorStoreFactory.add_documents_to_vectorstore(
            vectorstore=vectorstore,
            documents=texts,
        )

        # If add_documents_to_vectorstore doesn't return UUIDs, try to get them
        if not uuids:
            uuids = []
            if hasattr(vectorstore, "add_documents"):
                # Try to add documents and get IDs
                try:
                    uuids = vectorstore.add_documents(texts)
                except:
                    # If it fails, just use empty list
                    pass
        
        if hasattr(vectorstore, "close"):
            vectorstore.close()
        return {
            "status": "success",
            "indexed_documents": len(texts),
            "collection_name": collection_name,
            "vector_provider": vector_provider,
            "uuids": uuids or [],
        }

    async def _index_documents_async(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Index documents using File object with semantic chunking support."""

        # Handle File dataclass object
        file_obj = context.get("context")
        if not is_supported_file(file_obj):
            raise ValueError(f"File type not supported: {file_obj.documents_name}")

        try:
            content_string, file_metadata = await extract_file_content_async(file_obj)
            metadata = file_obj.metadata if hasattr(file_obj, "metadata") else {}
            collection_name = file_obj.collection_name
        except Exception as e:
            raise ValueError(f"Error extracting content from File object: {str(e)}")

        # Create embeddings using existing factory (needed for semantic chunking)
        embeddings_config = self.config.get("embeddings", {})
        embeddings = EmbeddingsFactory.create_embeddings(embeddings_config)

        # Create LLM for chunking if semantic chunking is enabled
        llm_config = self.config.get("llm", {})
        llm = LLMFactory.create_llm(llm_config)

        # Use semantic or traditional chunking based on configuration
        documents = [Document(page_content=content_string, metadata=metadata)]
        texts = await self._chunk_documents_async(
            documents,
            embeddings,
            llm=llm,
        )

        # Add metadata to chunks
        for text in texts:
            if not text.metadata:
                text.metadata = {}
            text.metadata.update(metadata)

        # Get vector store provider
        vector_provider = context.get("vector_provider") or self.config.get(
            "vector_store", {}
        ).get("provider", "qdrant")

        # Step 1: Create empty vector store asynchronously with config
        vectorstore = await VectorStoreFactory.create_vectorstore_async_with_config(
            provider=vector_provider,
            embeddings=embeddings,
            collection_name=collection_name,
            config=self.config,
        )

        # Step 2: Add documents to vector store concurrently using asyncio
        import asyncio

        async def add_batch_to_vectorstore(batch_docs):
            """Add a batch of documents to vector store."""
            return await VectorStoreFactory.add_documents_to_vectorstore_async(
                vectorstore=vectorstore,
                documents=batch_docs,
            )

        # Process documents in batches for concurrent indexing
        batch_size = embeddings_config[embeddings_config["provider"]].get("indexing_batch_size", 100)
        batches = [texts[i:i + batch_size] for i in range(0, len(texts), batch_size)]
        # Add all batches concurrently
        batch_tasks = [add_batch_to_vectorstore(batch) for batch in batches]
        batch_uuids = await asyncio.gather(*batch_tasks)
        # Flatten the UUID results from all batches
        uuids = [uuid for batch in batch_uuids if batch for uuid in batch]

        
        if hasattr(vectorstore, "aclose"):
            await vectorstore.aclose()
        # If add_documents_to_vectorstore_async doesn't return UUIDs, try to get them
        if not uuids:
            uuids = []
        return {
            "status": "success",
            "indexed_documents": len(texts),
            "collection_name": collection_name,
            "vector_provider": vector_provider,
            "uuids": uuids or [],
        }

    def _query_documents_sync(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Query documents using LangChain's synchronous methods.

        Note: This method is deprecated when using semantic RAG with async retrieval.
        Consider using _query_documents_async instead for better performance.
        """
        import asyncio

        query = context.get("query")
        if not query:
            raise ValueError("query is required")

        collection_name = context.get("collection_name")
        if not collection_name:
            raise ValueError("collection_name is required")

        # Get existing vector store using factory
        embeddings_config = self.config.get("embeddings", {})
        embeddings = EmbeddingsFactory.create_embeddings(embeddings_config)

        vector_provider = context.get("vector_provider") or self.config.get(
            "vector_store", {}
        ).get("provider", "qdrant")

        vectorstore = VectorStoreFactory.get_existing_vectorstore_with_config(
            provider=vector_provider,
            embeddings=embeddings,
            collection_name=collection_name,
            config=self.config,
        )

        # Create LLM using existing factory
        llm_config = self.config.get("llm", {})
        llm = LLMFactory.create_llm(llm_config)

        # Create retriever configuration
        retriever_config = self.config.get(
            "retriever", {"provider": "vector_store_retriever"}
        )

        filename = (
            {"filename": context.get("filename", None)}
            if context.get("filename", None) is not None
            else {}
        )

        combined_retriever = []
        for vs_id_metadata in context.get("vs_id", []):
            metadata = {**filename}
            # Only add vs_id to metadata if it's not empty
            if vs_id_metadata and vs_id_metadata.strip():
                metadata["vs_id"] = vs_id_metadata
            retriever = RetrieverFactory.create_retriever(
                config=retriever_config,
                vectorstore=vectorstore,
                llm=llm,
                metadata=metadata,
            )
            combined_retriever.append(retriever)
        retriever = (
            RetrieverFactory.combined_retriever(combined_retriever)
            if len(combined_retriever) > 1
            else combined_retriever[0]
        )

        # Create RAG chain using standard LangChain LCEL patterns
        chain = self._create_rag_chain(retriever, llm)

        # Check if using semantic RAG (which has async operations)
        rag_config = self.config.get("retrieval", {})
        use_semantic_rag = rag_config.get("use_semantic_chain", False)

        result = ""

        if use_semantic_rag:
            # Semantic chain uses async operations, so we need to run in event loop
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # If loop is already running, create a new task
                    import nest_asyncio

                    nest_asyncio.apply()
                    response = loop.run_until_complete(
                        chain.ainvoke({"question": query})
                    )
                else:
                    response = loop.run_until_complete(
                        chain.ainvoke({"question": query})
                    )
            except RuntimeError:
                # No event loop, create a new one
                response = asyncio.run(chain.ainvoke({"question": query}))
        else:
            # Standard chain - use synchronous invoke
            response = chain.invoke({"question": query})

        # Handle different response formats from semantic vs standard chains
        if "docs" in response:
            # Standard chain response
            docs = response["docs"]
            for doc in docs:
                result += doc.page_content + "\n"
        elif "documents" in response:
            # Semantic chain response
            docs = response["documents"]
            for doc in docs:
                result += doc.page_content + "\n"
            # If semantic chain already has an answer, use it
            if "answer" in response:
                result = response["answer"]

        if hasattr(vectorstore, "close"):
            vectorstore.close()
        return {
            "status": "success",
            "query": query,
            "answer": result,
            "collection_name": collection_name,
        }

    async def _query_documents_async(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Query documents using LangChain's asynchronous methods."""
        query = context.get("query")

        if not query:
            raise ValueError("query is required")

        collection_name = context.get("collection_name")
        if not collection_name:
            raise ValueError("collection_name is required")

        # Get existing vector store using factory
        embeddings_config = self.config.get("embeddings", {})
        embeddings = EmbeddingsFactory.create_embeddings(embeddings_config)

        vector_provider = context.get("vector_provider") or self.config.get(
            "vector_store", {}
        ).get("provider", "qdrant")

        vectorstore = (
            await VectorStoreFactory.get_existing_vectorstore_async_with_config(
                provider=vector_provider,
                embeddings=embeddings,
                collection_name=collection_name,
                config=self.config,
            )
        )

        # Create LLM using existing factory
        llm_config = self.config.get("llm", {})
        llm = LLMFactory.create_llm(llm_config)

        # Create retriever configuration
        retriever_config = self.config.get(
            "retriever", {"provider": "vector_store_retriever"}
        )

        filename = (
            {"filename": context.get("filename", None)}
            if context.get("filename", None) is not None
            else {}
        )

        combined_retriever = []
        vs_id_list = context.get("vs_id", [])
        if not vs_id_list:
            # If no vs_id provided, create a default retriever without vs_id filtering
            metadata = {**filename}
            retriever = RetrieverFactory.create_retriever(
                vectorstore,
                retriever_config.get("provider", "vector_store_retriever"),
                metadata=metadata,
                llm=llm,
            )
            combined_retriever.append(retriever)
        else:
            for vs_id_metadata in vs_id_list:
                metadata = {**filename}
                # Only add vs_id to metadata if it's not empty
                if vs_id_metadata and vs_id_metadata.strip():
                    metadata["vs_id"] = vs_id_metadata
                retriever = RetrieverFactory.create_retriever(
                    config=retriever_config,
                    vectorstore=vectorstore,
                    llm=llm,
                    metadata=metadata,
                )
                combined_retriever.append(retriever)
        retriever = (
            RetrieverFactory.combined_retriever(combined_retriever)
            if len(combined_retriever) > 1
            else combined_retriever[0]
        )

        # Create RAG chain using standard LangChain LCEL patterns
        chain = self._create_rag_chain(retriever, llm)

        # Use LangChain's asynchronous invoke
        result = ""

        response = await chain.ainvoke({"question": query})

        # Handle different response formats from semantic vs standard chains
        if "docs" in response:
            # Standard chain response
            docs = response["docs"]
            for doc in docs:
                result += doc.page_content + "\n"
        elif "documents" in response:
            # Semantic chain response
            docs = response["documents"]
            for doc in docs:
                result += doc.page_content + "\n"
            # If semantic chain already has an answer, use it
            if "answer" in response:
                result = response["answer"]
        if hasattr(vectorstore, "aclose"):
            await vectorstore.aclose()
        return {
            "status": "success",
            "query": query,
            "answer": result,
            "collection_name": collection_name,
        }

    def _create_rag_chain(self, retriever, llm: BaseLanguageModel):
        """Create RAG chain using semantic or standard patterns based on configuration."""

        # Check if semantic RAG is enabled
        rag_config = self.config.get("retrieval", {})
        use_semantic_rag = rag_config.get("use_semantic_chain", False)

        if use_semantic_rag:
            # Use semantic RAG chain with category awareness
            print("DEBUG: Using semantic RAG chain with category awareness")
            semantic_chain = create_semantic_rag_chain(
                retriever=retriever,
                llm=llm,
                enable_category_aware_prompts=rag_config.get(
                    "enable_category_prompts", True
                ),
                enable_context_enhancement=rag_config.get(
                    "enable_context_enhancement", True
                ),
                enable_llm_generation=rag_config.get("enable_llm_generation", False),
            )
            return semantic_chain.create_chain()

        else:
            # Use standard LangChain LCEL chain pattern
            print("DEBUG: Using standard RAG chain")

            def format_docs(docs):
                print(f"DEBUG: Retrieved {len(docs)} documents:")
                for i, doc in enumerate(docs):
                    metadata_filename = (
                        doc.metadata.get("filename", "NO_FILENAME")
                        if hasattr(doc, "metadata")
                        else "NO_METADATA"
                    )
                    # Show category information if available
                    category = (
                        doc.metadata.get("category", "no_category")
                        if hasattr(doc, "metadata")
                        else "no_metadata"
                    )
                    chunk_method = (
                        doc.metadata.get("chunk_method", "unknown")
                        if hasattr(doc, "metadata")
                        else "unknown"
                    )

                    content_preview = (
                        doc.page_content[:100] + "..."
                        if len(doc.page_content) > 100
                        else doc.page_content
                    )
                    print(
                        f"  Doc {i}: filename='{metadata_filename}', category='{category}', method='{chunk_method}', content='{content_preview}'"
                    )
                return "\n\n".join(doc.page_content for doc in docs)

            rag_chain = RunnablePassthrough() | {  # add this to convert dict to Runable which can be used in pipe of LangChain
                "context": RunnableLambda(lambda x: x["question"])
                | retriever
                | RunnableLambda(format_docs),
                "question": RunnableLambda(lambda x: x["question"]),
                "docs": RunnableLambda(lambda x: x["question"]) | retriever,
            }

            return rag_chain

    async def _chunk_documents_async(
        self,
        documents: List,
        embeddings,
        llm,
    ):
        """Chunk documents using the configured strategy asynchronously."""
        chunking_config = self.config.get("chunking", {})
        try:
            # Use factory to create chunker with LLM
            chunker = ChunkerFactory.create_chunker(
                config=chunking_config,
                embeddings=embeddings,
                llm=llm,
            )

            # Use async split if available for better performance
            if hasattr(chunker, "asplit_documents"):
                return await chunker.asplit_documents(documents)
            else:
                return chunker.split_documents(documents)
        except ValueError:
            # Fallback to traditional chunking if factory fails
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunking_config.get("chunk_size", 1000),
                chunk_overlap=chunking_config.get("chunk_overlap", 200),
            )
            return splitter.split_documents(documents)

    def _chunk_documents(
        self,
        documents: List,
        embeddings,
        llm,
        category: Optional[str] = None,
    ):
        """Chunk documents using the configured strategy."""
        chunking_config = self.config.get("chunking", {})
        method = chunking_config.get("method", "standard")

        try:
            # Use factory to create chunker with LLM
            chunker = ChunkerFactory.create_chunker(
                config=chunking_config,
                embeddings=embeddings,
                llm=llm,
            )
                # Use standard chunking
            return chunker.split_documents(documents)
        except ValueError:
            # Fallback to traditional chunking if factory fails
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunking_config.get("chunk_size", 1000),
                chunk_overlap=chunking_config.get("chunk_overlap", 200),
            )
            return splitter.split_documents(documents)

    def _get_db_connection(self):
        """Create a connection to the PostgreSQL database using RAGPlugin config."""
        try:
            # Get PGVector config from RAGPlugin config
            pgvector_config = self.config["vector_store"].get("pgvector", {})

            # Fallback to environment variables if not in config
            host = pgvector_config.get("host", os.getenv("PGVECTOR_HOST", "localhost"))
            port = pgvector_config.get("port", int(os.getenv("PGVECTOR_PORT", 5432)))
            user = pgvector_config.get("user", os.getenv("PGVECTOR_USER", "postgres"))
            password = pgvector_config.get("password", os.getenv("PGVECTOR_PASSWORD"))
            database = pgvector_config.get(
                "database", os.getenv("PGVECTOR_DATABASE", "vector_db")
            )

            if not password:
                raise ValueError(
                    "PGVector password not found in config or environment variables"
                )

            conn = psycopg2.connect(
                host=host, port=port, user=user, password=password, database=database
            )
            return conn
        except Exception as e:
            raise ValueError(f"Database connection failed: {str(e)}")

    def _get_qdrant_client(self):
        """Get Qdrant client using RAGPlugin configuration."""
        try:
            from qdrant_client import QdrantClient

            # Get Qdrant config from RAGPlugin config
            qdrant_config = self.config.vector_store.get("qdrant", {})

            # Fallback to environment variables if not in config
            host = qdrant_config.get("host", os.getenv("QDRANT_HOST", "localhost"))
            port = qdrant_config.get("port", int(os.getenv("QDRANT_PORT", 6333)))
            api_key = qdrant_config.get("api_key", os.getenv("QDRANT_API_KEY"))
            https = qdrant_config.get(
                "https", os.getenv("QDRANT_HTTPS", "false").lower() == "true"
            )

            # Note: api_key can be None for local development
            client = QdrantClient(
                host=host,
                port=port,
                api_key=api_key,
                https=https,
            )
            return client

        except ImportError as e:
            raise ValueError(
                "Qdrant dependencies not installed. Install with: pip install qdrant-client"
            ) from e
        except Exception as e:
            raise ValueError(f"Failed to connect to Qdrant: {str(e)}") from e

    def _find_and_delete_from_qdrant(
        self, collection_name: str, search_criteria: Dict[str, Any]
    ) -> int:
        """Find and delete vectors from Qdrant based on search criteria."""
        try:
            from qdrant_client.http import models

            client = self._get_qdrant_client()

            # Build filter conditions based on search criteria
            must_conditions = []

            # Handle unique_filename if provided
            if "unique_filename" in search_criteria:
                must_conditions.append(
                    models.FieldCondition(
                        key="metadata.unique_filename",
                        match=models.MatchValue(
                            value=search_criteria["unique_filename"]
                        ),
                    )
                )

            # Handle filename if provided
            if "filename" in search_criteria:
                must_conditions.append(
                    models.FieldCondition(
                        key="metadata.filename",
                        match=models.MatchValue(value=search_criteria["filename"]),
                    )
                )

            # Handle source_path if provided
            if "source_path" in search_criteria:
                must_conditions.append(
                    models.FieldCondition(
                        key="metadata.source_path",
                        match=models.MatchValue(value=search_criteria["source_path"]),
                    )
                )

            # Handle category if provided
            if "category" in search_criteria:
                must_conditions.append(
                    models.FieldCondition(
                        key="metadata.category",
                        match=models.MatchValue(value=search_criteria["category"]),
                    )
                )

            # If no specific criteria, delete all in collection
            if not must_conditions and search_criteria.get("delete_all"):
                # Delete all points in collection
                operation_info = client.delete(
                    collection_name=collection_name,
                    points_selector=models.FilterSelector(
                        filter=models.Filter(must=[])
                    ),
                )
            elif must_conditions:
                # Create filter with all conditions
                filter_condition = models.Filter(must=must_conditions)

                # First, scroll to find matching points to count them
                scroll_result = client.scroll(
                    collection_name=collection_name,
                    scroll_filter=filter_condition,
                    limit=10000,  # Large limit to get all matching points
                    with_payload=False,
                    with_vectors=False,
                )

                # Count the matching points
                matching_count = len(scroll_result[0])

                # Delete points with the filter
                operation_info = client.delete(
                    collection_name=collection_name,
                    points_selector=models.FilterSelector(filter=filter_condition),
                )

                return matching_count
            else:
                raise ValueError(
                    "No search criteria provided and delete_all not set to True"
                )

            # For delete_all case, try to get collection info for count
            try:
                collection_info = client.get_collection(collection_name)
                return (
                    collection_info.points_count
                    if hasattr(collection_info, "points_count")
                    else 0
                )
            except:
                return 0

        except Exception as e:
            raise ValueError(f"Qdrant deletion failed: {str(e)}") from e

    def _delete_vectors_from_qdrant(
        self, collection_name: str, unique_filename: str
    ) -> int:
        """Delete vectors from Qdrant by unique_filename in metadata."""
        return self._find_and_delete_from_qdrant(
            collection_name, {"unique_filename": unique_filename}
        )

    def _delete_vectors_by_unique_filename(
        self, collection_name: str, unique_filename: str
    ) -> int:
        """Delete vectors from PostgreSQL database by unique_filename in metadata."""
        conn = None
        cursor = None
        try:
            conn = self._get_db_connection()
            cursor = conn.cursor()

            # Delete query using JSON operator to search in cmetadata
            delete_query = sql.SQL(
                """
                DELETE FROM langchain_pg_embedding 
                WHERE cmetadata::jsonb ->> 'unique_filename' = %s
                AND collection_id = (
                    SELECT uuid FROM langchain_pg_collection 
                    WHERE name = %s
                )
            """
            )

            cursor.execute(delete_query, (unique_filename, collection_name))
            deleted_count = cursor.rowcount
            conn.commit()

            return deleted_count

        except Exception as e:
            if conn:
                conn.rollback()
            raise ValueError(f"Database deletion failed: {str(e)}")
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    def _delete_from_configured_store(
        self, collection_name: str, unique_filename: str
    ) -> Dict[str, Any]:
        """Delete vectors from the configured vector store provider."""
        # Get vector store provider from config
        vector_provider = self.config.get("vector_store", {}).get("provider", "qdrant")

        result = {
            "provider": vector_provider,
            "success": False,
            "count": 0,
            "error": None,
        }

        try:
            if vector_provider.lower() == "pgvector":
                # Check if pgvector is configured
                if "pgvector" not in self.config["vector_store"]:
                    raise ValueError(
                        "PGVector provider selected but pgvector config not found"
                    )

                deleted_count = self._delete_vectors_by_unique_filename(
                    collection_name, unique_filename
                )
                result["success"] = True
                result["count"] = deleted_count

            else:  # Default to qdrant
                # Check if qdrant is configured
                if "qdrant" not in self.config:
                    raise ValueError(
                        "Qdrant provider selected but qdrant config not found"
                    )

                deleted_count = self._delete_vectors_from_qdrant(
                    collection_name, unique_filename
                )
                result["success"] = True
                result["count"] = deleted_count

        except Exception as e:
            result["error"] = str(e)

        return result

    def _delete_vectors_sync(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Delete vectors synchronously from configured vector store based on unique_filename in metadata."""
        collection_name = context.get("collection_name")
        if not collection_name:
            raise ValueError("collection_name is required for deletion")

        unique_filename = context.get("unique_filename")
        if not unique_filename:
            raise ValueError("unique_filename is required for deletion")

        # Delete from configured store only
        result = self._delete_from_configured_store(collection_name, unique_filename)

        # Prepare response message
        if result["success"]:
            message = f"Successfully deleted {result['count']} vectors from {result['provider']} collection '{collection_name}' with unique_filename '{unique_filename}'"
            status = "success"
        else:
            message = f"Failed to delete from {result['provider']}: {result['error']}"
            status = "error"

        return {
            "status": status,
            "message": message,
            "count": result["count"],
            "collection_name": collection_name,
            "unique_filename": unique_filename,
            "provider": result["provider"],
            "error": result["error"],
        }

    async def _delete_vectors_async(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Delete vectors asynchronously based on unique_filename in metadata."""
        # For now, just call the sync version since psycopg2 is not async
        # In a production environment, you'd want to use asyncpg or similar
        return self._delete_vectors_sync(context)

    def create_mcp_tools(self, tool_type="query"):
        """Create MCP tools for this RAG plugin.

        Returns:
            List of MCP tools configured with this plugin
        """
        from ..tools import RAGQueryTool

        return [RAGQueryTool(rag_plugin=self)]

    def export_to_mcp_server(self, server):
        """Export RAG functionality as MCP tools to an MCP server.

        Args:
            server: MCPServer instance to add tools to

        Returns:
            List of tool names that were added
        """
        tools = self.create_mcp_tools()
        tool_names = []

        for tool in tools:
            server.add_tool(tool)
            tool_names.append(tool.get_metadata().name)

        return tool_names
