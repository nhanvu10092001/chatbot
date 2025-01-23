from .abs_process.abs_process import AbstractProcess
from openai import OpenAI
from hlg_rag_utils import AutoElasticSearchProcessor
from langchain_openai import OpenAIEmbeddings
class LangchainELCSearch(AbstractProcess):
    def __init__(self, elasticsearch_url: str, auth: tuple, embedding_api_key: str, vector_db_id:str, index_name: str):
        self.vector_db_id=vector_db_id
        self.auto_search = AutoElasticSearchProcessor(
            host=elasticsearch_url,
            es_config={
                "ssl_verify": {
                    "verify_certs": False,
                    "http_auth": auth,
                },
                "index_name": index_name,
            },
            emb_model="openai",
            emb_model_config={"model": "text-embedding-3-small","api_key":embedding_api_key},
            word_limit=500
            )

    def _pre_process(self, input_data: tuple, **kwargs):
        """
        Prepares the input query by embedding it.
        Takes a tuple (query, rerank) and prepares it for the search.
        """
        query, rerank = input_data  # Unpacking the input tuple
        # You can add more pre-processing steps here if needed, such as embedding the query
        return query, rerank

    def _main_process(self, input_data: tuple, **kwargs):
        """
        Executes the search on Elasticsearch using the query vector.
        Takes a tuple (query, rerank) as input.
        """
        query, rerank = input_data  # Unpacking the input tuple
        
        if rerank:
            results = self.auto_search.rerank_search(query, vector_db_id=self.vector_db_id, top_k=5)
        else:
            results = self.auto_search.search(query, vector_db_id=self.vector_db_id, top_k=20)
        return results
    
    def _post_process(self, search_results, **kwargs):
        """
        Post-processes the results for final output as a single string.
        """
        # Join all result texts into a single string with a separator
        return "\n\n".join(result["text"] for result in search_results)
