from .abs_process.abs_process import AbstractProcess
from elasticsearch import Elasticsearch


class ElasticSearch(AbstractProcess):
    def __init__(self, port: list, auth: list):
        self.es = Elasticsearch(
            port,
            http_auth=auth,
            verify_certs=False,
        )

    def _pre_process(self, input, **kwargs):
        input  = {
            "knn": {
                "field": "embedding",  # Tên trường lưu embedding
                "query_vector": [0.1, 0.2, 0.3],  # Vector truy vấn
                "k": kwargs.get("k", 3),  # Số lượng kết quả muốn trả về
                "num_candidates": 10,  # Số lượng ứng viên
            }
        }
        return input

    def _main_process(self, input, **kwargs):
        return self.es.search(index=input)

    def _post_process(self, input, **kwargs):
        return input
