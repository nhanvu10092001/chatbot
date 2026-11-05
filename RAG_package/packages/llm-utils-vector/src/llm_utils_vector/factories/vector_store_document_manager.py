"""Document management operations for vector stores."""

from typing import List

from langchain_core.documents import Document
from langchain_core.vectorstores import VectorStore

from ..exceptions import VectorStoreDocumentError


class VectorStoreDocumentManager:
    """Manages document operations for vector stores."""

    @staticmethod
    def add_documents(
        vectorstore: VectorStore,
        documents: List[Document],
        **kwargs,
    ) -> VectorStore:
        """Add documents to an existing vector store synchronously.

        Args:
            vectorstore: Vector store instance to add documents to
            documents: Documents to index
            **kwargs: Additional provider-specific options

        Returns:
            VectorStore: The vector store instance with added documents

        Raises:
            VectorStoreDocumentError: If adding documents fails
        """
        valid_docs = [
            doc for doc in (documents or [])
            if getattr(doc, "page_content", None) and str(doc.page_content).strip()
        ]
        if not valid_docs:
            return []
        try:
            res = vectorstore.add_documents(valid_docs, **kwargs)
            return res if res is not None else vectorstore
        except Exception as e:
            raise VectorStoreDocumentError(
                f"Failed to add documents to vector store: {str(e)}"
            ) from e

    @staticmethod
    async def add_documents_async(
        vectorstore: VectorStore,
        documents: List[Document],
        **kwargs,
    ) -> VectorStore:
        """Add documents to an existing vector store asynchronously.

        Args:
            vectorstore: Vector store instance to add documents to
            documents: Documents to index
            **kwargs: Additional provider-specific options

        Returns:
            VectorStore: The vector store instance with added documents

        Raises:
            VectorStoreDocumentError: If adding documents fails
        """
        valid_docs = [
            doc for doc in (documents or [])
            if getattr(doc, "page_content", None) and str(doc.page_content).strip()
        ]
        if not valid_docs:
            return []
        try:
            response = await vectorstore.aadd_documents(valid_docs, **kwargs)
            return response
        except Exception as e:
            raise VectorStoreDocumentError(
                f"Failed to add documents to vector store: {str(e)}"
            ) from e
