from .abs_process.abs_process import AbstractProcess
from langchain_community.vectorstores.elastic_vector_search import ElasticVectorSearch
from langchain_openai import OpenAIEmbeddings
from langchain.retrievers.document_compressors.flashrank_rerank import FlashrankRerank
from langchain.retrievers import ContextualCompressionRetriever
from flashrank import Ranker


class LangchainELCSearch(AbstractProcess):
    def __init__(self, elasticsearch_url: str, auth: tuple, embedding_api_key: str, index_name: str, model_name: str):
        # Initialize embedding model and vector store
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

        # Initialize Flashrank reranker
        self._flashrank_client = Ranker(model_name=model_name)
        self._reranker = FlashrankRerank(client=self._flashrank_client, top_n=3, model=model_name)
        self._compression_retriever = ContextualCompressionRetriever(
            base_compressor=self._reranker,
            base_retriever=self._vector_store
        )

    def _pre_process(self, input: str, **kwargs):
        """
        Prepares the input query by embedding it and prepares query data.
        """
        embedding = self._embedding_model.embed_query(input)
        query_data = {"query_vector": embedding, "top_k": kwargs.get("top_k", 2)}
        return query_data

    def _main_process(self, query_data: dict, **kwargs):
        """
        Executes the search on Elasticsearch using the query vector.
        """
        top_k = query_data.get("top_k", 2)
        query_vector = query_data["query_vector"]
        results = self._vector_store.search(query_vector=query_vector, top_k=top_k)
        return results

    def _post_process(self, results, **kwargs):
        """
        Processes the retrieved results and optionally applies additional filters or processing.
        """
        rerank = kwargs.get("rerank", False)
        if rerank:
            # Apply reranking if needed
            reranker = FlashrankRerank(
                client=Ranker(model_name="ms-marco-MultiBERT-L-12"),
                top_n=kwargs.get("top_n", 3),
                model="ms-marco-MultiBERT-L-12",
            )
            results = reranker.rerank(results)
        return results
