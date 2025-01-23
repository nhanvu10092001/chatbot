from .abs_process.abs_process import AbstractProcess
from openai import OpenAI
from hlg_rag_utils import AutoElasticSearchProcessor
from langchain_community.vectorstores.elastic_vector_search import ElasticVectorSearch
from langchain_openai import OpenAIEmbeddings
class LangchainELCSearch(AbstractProcess):
    def __init__(self, elasticsearch_url: str, auth: tuple, embedding_api_key: str, index_name: str):
        self._embedding_model = OpenAIEmbeddings(api_key=embedding_api_key, model="text-embedding-3-small")
        self._vector_store = ElasticVectorSearch(
            elasticsearch_url=elasticsearch_url,
            ssl_verify={
                "verify_certs": False,
                "http_auth": auth,
            },
            index_name=index_name,
            embedding=self._embedding_model,
        )

    def _pre_process(self, query: str, **kwargs):
        """
        Prepares the input query by embedding it.
        """
        return query

    def _main_process(self, query: str, **kwargs):
        """
        Executes the search on Elasticsearch using the query vector.
        """
        auto_search = AutoElasticSearchProcessor(self._vector_store, word_limit=500)
        vector_db_id=auto_search.search_all()
        results = auto_search.search(query, vector_db_id=vector_db_id, top_k=2)
        return results

    def _post_process(self, search_results, **kwargs):
        """
        Post-processes the results for final output.
        """
        return [result["text"] for result in search_results]
