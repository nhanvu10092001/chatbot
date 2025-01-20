# Interface for Embedding Model
from abc import ABC, abstractmethod

class EmbeddingModelInterface(ABC):
    @abstractmethod
    def embed(self, text: str):
        """
        Generate an embedding for the given text.

        Args:
            text (str): The text to embed.

        Returns:
            list[float]: The embedding vector.
        """
        pass
