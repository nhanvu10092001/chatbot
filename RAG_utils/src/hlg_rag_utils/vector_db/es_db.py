from elasticsearch import Elasticsearch

from ..abs_interface.vector_db_interface import VectorDBInterface
import uuid


class ElasticsearchDB(VectorDBInterface):
    def __init__(
        self,
        host="http://localhost:9200",
        index_name="text_embeddings",
        username=None,
        password=None,
        verify_certs=False,
    ):
        """
        Initialize the Elasticsearch client with optional authentication.

        Args:
            host (str): Elasticsearch host URL.
            index_name (str): Name of the Elasticsearch index.
            username (str, optional): Elasticsearch username.
            password (str, optional): Elasticsearch password.
            ca_certs (bool or str, optional): Path to CA certs on disk or False to disable SSL verification.
        """
        if username and password:
            self.es = Elasticsearch(
                host, http_auth=(username, password), verify_certs=verify_certs
            )
        else:
            self.es = Elasticsearch(host, verify_certs=verify_certs)
        self.index_name = index_name

    def create_index(self, index_name: str, mapping: dict):
        """
        Create an index in the Elasticsearch database with the specified name and mapping.

        Args:
            index_name (str): The name of the index to be created.
            mapping (dict): The mapping configuration for the index.

        Returns:
            None
        """
        version_num = self.es.info()["version"]["number"][0]
        version_num = int(version_num)
        if not self.es.indices.exists(index=index_name):
            if version_num >= 8:
                self.es.indices.create(index=index_name, mapping=mapping)
            else:
                self.es.indices.create(index=index_name, body={"mappings": mapping})

    def save(self, document: dict, vector_id: str = None) -> str:
        """
        Save a document to Elasticsearch with the specified vector ID.

        Args:
            document (dict): The document containing text and embedding.
            vector_id (str, optional): The unique vector ID. If None, a UUID is generated.

        Returns:
            str: The ID used to save the document.
        """
        if vector_id is None:
            vector_id = str(uuid.uuid4())  # Generate a unique ID if not provided
        document["vector_id"] = vector_id
        self.es.index(index=self.index_name, document=document)
        print(
            f"Saved document with vector ID '{vector_id}' to Elasticsearch index '{self.index_name}'."
        )
        return vector_id

    def search(self, query_vector: list, vector_id: str, top_k: int = 5) -> list:
        """
        Search for documents in Elasticsearch using vector similarity within a specific vector_id.

        Args:
            query_vector (list): The query vector to search for.
            vector_id (str): The specific vector_id to filter the search by.
            top_k (int, optional): The number of closest results to return. Defaults to 5.

        Returns:
            list: The list of documents matching the search criteria within the specified vector_id.
        """
        # Elasticsearch query for dense vector search using cosine similarity, filtered by vector_id
        body = {
            "size": top_k,  # Retrieve the top K results
            "query": {
                "script_score": {
                    "query": {"bool": {"filter": {"match": {"vector_id": vector_id}}}},
                    "script": {
                        "source": "cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                        "params": {"query_vector": query_vector},
                    },
                }
            },
            # "sort": [{"_score": {"order": "desc"}}],
        }

        # Perform search
        response = self.es.search(index=self.index_name, body=body)

        # Extract the relevant parts of the response
        results = []
        for hit in response["hits"]["hits"]:
            document = hit["_source"]
            document["score"] = hit["_score"]
            results.append(document)

        return results

    def search_all(self, vector_id: str) -> list:
        """
        Searches for all documents in the Elasticsearch index that match the given vector_id.

        Args:
            vector_id (str): The ID of the vector to search for.

        Returns:
            list: A list of documents that match the given vector_id. Each document includes its score.
        """
        body = {
            "query": {
                "match": {
                    "vector_id": vector_id  # Match documents where vector_id equals the specified value
                }
            }
        }

        # Perform search
        response = self.es.search(index=self.index_name, body=body)

        # Extract the relevant parts of the response
        results = []
        for hit in response["hits"]["hits"]:
            document = hit["_source"]
            document["score"] = hit["_score"]
            results.append(document)

        return results
