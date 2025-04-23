import uuid
from langchain_openai import ChatOpenAI
from langchain.chains.summarize import load_summarize_chain
from langchain.schema import Document
from nltk.tokenize import sent_tokenize
import nltk
from ..abs_interface import EmbeddingModelInterface, VectorDBInterface

nltk.download("punkt_tab")


class TextEmbProcessor:
    def __init__(
        self,
        vector_db: VectorDBInterface,
        embedding_model: EmbeddingModelInterface,
        word_limit: int = 128000,  # Default word limit, can be adjusted
    ):
        """
        Initialize the TextEmbProcessor with a vector DB, embedding model, and word limit.

        Args:
            vector_db (VectorDBInterface): The vector database interface for saving embeddings.
            embedding_model (EmbeddingModelInterface): The embedding model interface for creating embeddings.
            word_limit (int, optional): The word limit to use for chunking long text. Defaults to 128000.
        """
        self.vector_db = vector_db
        self.embedding_model = embedding_model
        self.word_limit = word_limit  # Store the word limit for use in text processing

    def sentence_chunk_text(self, text: str) -> list:
        """
        Splits the input text into chunks of sentences, ensuring that each chunk does not exceed a specified word limit.

        Args:
            text (str): The input text to be chunked.

        Returns:
            list: A list of text chunks, where each chunk is a string containing a group of sentences.
        """
        # Tokenize the text into sentences
        sentences = sent_tokenize(text)

        chunks = []
        current_chunk = []
        current_chunk_word_count = 0

        # Loop through sentences and group them into chunks
        for sentence in sentences:
            # Strip extra spaces from the sentence
            sentence = sentence.strip()
            sentence_word_count = len(sentence.split())

            # If adding this sentence exceeds the word limit, start a new chunk
            if current_chunk_word_count + sentence_word_count > self.word_limit:
                # Join the current chunk into a single string and add it to chunks
                chunks.append(" ".join(current_chunk))
                # Reset the current chunk and word count
                current_chunk = [sentence]
                current_chunk_word_count = sentence_word_count
            else:
                # Otherwise, add the sentence to the current chunk
                current_chunk.append(sentence)
                current_chunk_word_count += sentence_word_count

        # Add any remaining sentences as the last chunk
        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks

    def process_long_text(
        self,
        *texts,
        text_processing_type: str = "summary",
        summary_method: str = "stuff",
    ):
        """
        Processes long text using either summarization or chunking, based on whether the text exceeds the word limit.

        Args:
            text (str): The text to be processed.
            text_processing_type (str, optional): The type of text processing to use.
                Must be one of ["summary", "chunking"]. Defaults to "summary".
            summary_method (str, optional): The method of summarization to use.
                Must be one of ["stuff", "map_reduce", "refine"]. Defaults to "stuff".

        Returns:
            str or list: The processed text (summarized or chunked).

        Raises:
            ValueError: If an invalid text_processing_type or summary_method is provided.
        """
        # Validate text processing type
        valid_processing_types = ["summary", "chunking"]
        if text_processing_type not in valid_processing_types:
            raise ValueError(
                f"Invalid text_processing_type. Choose one of: {valid_processing_types}"
            )

        # Validate summary method
        valid_summary_methods = ["stuff", "map_reduce", "refine"]
        if summary_method not in valid_summary_methods:
            raise ValueError(
                f"Invalid summary_method. Choose one of: {valid_summary_methods}"
            )

        # Combine all input texts into one long text
        long_text = "\n\n".join(texts)

        # If text length is below the word limit, return the original text
        if len(long_text.strip().split(" ")) <= self.word_limit:
            return [long_text]

        # Handle chunking separately
        if text_processing_type == "chunking":
            # If text exceeds the word limit, chunk it
            chunks = self.sentence_chunk_text(long_text)
            return chunks

        # If summarization is selected, handle text processing by summarizing
        documents = [
            Document(page_content=long_text)
        ]  # Convert text to Document for processing

        # Initialize the LLM (use appropriate model)
        llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

        # Load the appropriate summarization chain
        summarize_chain = load_summarize_chain(llm, chain_type=summary_method)
        summary = summarize_chain.run(documents)  # Summarize the document

        return [summary]

    def embed_text(self, text: str) -> list:
        """
        Embeds the given text using the embedding model.

        Args:
            text (str): The input text to embed.

        Returns:
            list: The generated embedding vector for the input text.
        """
        return self.embedding_model.embed(text)

    def save_to_db(self, document: dict, vector_id: str = None) -> str:
        """
        Saves the given document to the vector database.

        Args:
            document (dict): The document containing the text and its embedding.
            vector_id (str, optional): The vector store ID for the document. If None, an ID is generated.

        Returns:
            str: The ID used to save the document.
        """
        return self.vector_db.save(document, vector_id)

    def embed_and_save(
        self,
        *text: str,
        vector_db_id: str = None,
        text_processing_type: str = "summary",
        summary_method: str = "stuff",
    ):
        """
        Embeds text and saves it to the vector database.

        Args:
            text (str): The input text to process.
            vector_id (str, optional): The vector store ID for the document. If None, an ID is generated.
            text_processing_type (str): The type of text processing ('summary' or 'chunking').
            summary_method (str): The summarization method ('stuff', 'map_reduce', 'refine').
        """
        # Process the text with the selected text processing type
        processed_text = self.process_long_text(
            *text,
            text_processing_type=text_processing_type,
            summary_method=summary_method,
        )

        if vector_db_id is None:
            vector_db_id = str(uuid.uuid4())  # Generate a unique ID if not provided

        if text_processing_type == "chunking":
            # If chunking, save each chunk as a separate document
            for i, chunk in enumerate(processed_text):
                chunk_embedding = self.embed_text(chunk)  # Embed the chunk
                document = {"text": chunk, "embedding": chunk_embedding}
                vector_db_id = self.save_to_db(document, vector_db_id)  # Save to DB
                print(f"Chunk {i+1} saved with vector ID: {vector_db_id}")
        else:
            # For summarization, save the processed (summarized) text
            vector = self.embed_text(processed_text[0])  # Embed the summarized text
            document = {"text": processed_text[0], "embedding": vector}
            vector_db_id = self.save_to_db(document, vector_db_id)  # Save to DB
            print(f"Document saved with vector ID: {vector_db_id}")

        return vector_db_id

    def search(
        self,
        query_text: str,
        vector_id: str,
        top_k: int = 5,
    ):
        """
        Search for the most similar documents based on the query text.

        Args:
            query_text (str): The query text to search for.
            vector_id (str): The identifier for the vector space to search within.
            top_k (int, optional): The number of top results to return. Defaults to 5.
        Returns:
            list: A list of documents that are most similar to the query.
        """
        # Embed the query text
        query_vector = self.embedding_model.embed(query_text)

        # Perform the search using the vector database
        results = self.vector_db.search(query_vector, vector_id, top_k=top_k)

        return results
