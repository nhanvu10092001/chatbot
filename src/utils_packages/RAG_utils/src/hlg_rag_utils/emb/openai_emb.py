from langchain.embeddings import OpenAIEmbeddings

from ..abs_interface.emb_model_interface import EmbeddingModelInterface

# OpenAI embedding model implementation of EmbeddingModelInterface
class OpenAIEmbeddingModel(EmbeddingModelInterface):
    def __init__(self):
        self.embedding_model = OpenAIEmbeddings()

    def embed(self, text: str):
        """
        Generate an embedding for the given text using OpenAI.

        Args:
            text (str): The text to embed.

        Returns:
            list[float]: The embedding vector.
        """
        return self.embedding_model.embed_query(text)
