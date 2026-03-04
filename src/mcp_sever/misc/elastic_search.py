import os

from langchain_elasticsearch import ElasticsearchStore
from langchain_openai import OpenAIEmbeddings
from const import ELASTICSEARCH_URL, ELASTICSEARCH_INDEX, ELASTICSEARCH_USERNAME, ELASTICSEARCH_PASSWORD
MODEL_NAMES = "text-embedding-3-small"

# Lazy-initialized — only created on first call to elastic_retrieve_embedding()
# so the MCP server can start even when Elasticsearch is not available yet.
_elastic_vector_search = None


def _get_elastic_store() -> ElasticsearchStore:
    global _elastic_vector_search
    if _elastic_vector_search is None:
        embeddings = OpenAIEmbeddings(model=MODEL_NAMES)
        _elastic_vector_search = ElasticsearchStore(
            es_url=ELASTICSEARCH_URL,
            index_name=ELASTICSEARCH_INDEX,
            embedding=embeddings,
            es_user=ELASTICSEARCH_USERNAME,
            es_password=ELASTICSEARCH_PASSWORD,
            es_params={"verify_certs": False},
        )
    return _elastic_vector_search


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

    result_query = _get_elastic_store().similarity_search(query=query, k=k)

    return {
        "message": "Extraction complete",
        "result": result_query[0].page_content,
        "metadata": [result_query[i].metadata for i in range(len(result_query))],
    }
