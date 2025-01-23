from abc import ABC, abstractmethod
from typing import Any, List


# Interface for Vector Database
class VectorDBInterface(ABC):

    @abstractmethod
    def create_index(self, index_name: str, mapping: dict):
        pass

    @abstractmethod
    def save(self, document: dict, vector_id: str = None) -> str:
        """
        Save the document in the vector database with the given vector ID.

        Args:
            document (dict): The document to save, containing text and embedding.
            vector_id (str, optional): The unique vector ID in the vector store. If None, an ID is generated.

        Returns:
            str: The ID used to save the document.
        """
        pass

    @abstractmethod
    def search(self, query_vector: list, vector_id: str, top_k: int = 5) -> List[Any]:
        """
        Search for the most similar vectors/documents in the database based on the query vector.

        Args:
            query_vector (list): The vector representation of the query to search for.
            vector_id (str): The unique vector ID in the vector store.
            top_k (int, optional): The number of closest results to return. Defaults to 5.

        Returns:
            List[Any]: A list of documents or results.
        """
        pass
