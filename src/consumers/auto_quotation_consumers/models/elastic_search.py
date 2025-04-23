from .abs_process.abs_process import AbstractProcess
from elasticsearch import Elasticsearch
from openai import OpenAI

class ELCSearch(AbstractProcess):
    def __init__(self, port: list, auth: list, embedding_api_key: str):
        self._es = Elasticsearch(
            port,
            http_auth=auth,
            verify_certs=False,
        )
        self._openai_client = OpenAI(api_key=embedding_api_key)

    def _pre_process(self, input, **kwargs):
        vector_emb = (
            self._openai_client.embeddings.create(
                input=input, model="text-embedding-3-small"
            )
            .data[0]
            .embedding
        )
        input = {
            "knn": {
                "field":  "embedding",  # Tên trường lưu embedding
                "query_vector": vector_emb,  # Vector truy vấn
                "k": kwargs.get("k", 3),  # Số lượng kết quả muốn trả về
                "num_candidates": 10,  # Số lượng ứng viên
            }
        }

        return input

    def _main_process(self, input, **kwargs):

        return self._es.search(index = kwargs.get("index", "embeddings"), query=input)["hits"]["hits"][0]["_source"]["text"]

    def _post_process(self, input, **kwargs):
        return input
