import os

from langchain_elasticsearch import ElasticsearchStore
from langchain_openai import OpenAIEmbeddings

MODEL_NAMES = "text-embedding-3-small"


embeddings = OpenAIEmbeddings(model=MODEL_NAMES)

elastic_vector_search = ElasticsearchStore(
    es_url=os.getenv("ELASTICSEARCH_URL"),
    index_name=os.getenv("ELASTICSEARCH_INDEX_NAME", "embedding"),
    embedding=embeddings,
    es_user=os.getenv("ELASTICSEARCH_USERNAME", "elastic"),
    es_password=os.getenv("ELASTICSEARCH_PASSWORD", "elastic"),
    es_params={"verify_certs": False},
)


def elastic_retrieve_embedding(query: str, k: int = 1) -> dict:
    """
    This Python function retrieves an embedding from an Elasticsearch index based on context files,
    processes the data, performs a similarity search, reconstructs an Excel file, and returns the
    reconstructed file as a response.

    :param context_files: The `elastic_retrieve_embedding` function is an asynchronous function that
    retrieves an embedding from an Elasticsearch database based on the context files provided. Here's a
    breakdown of the function and its parameters:
    :type context_files: List[UploadFile]
    :return: The function `elastic_retrieve_embedding` returns a FileResponse object containing the path
    to the generated Excel file, with the specified media type and filename.
    """

    result_query = elastic_vector_search.similarity_search(query=query, k=k)

    return {
        "message": "Extraction complete",
        "result": result_query[0].page_content,
        "metadata": [result_query[i].metadata for i in range(len(result_query))],
    }
