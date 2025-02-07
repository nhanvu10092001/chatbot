import json
import logging
from openai import OpenAI
import random
from elasticsearch import Elasticsearch
from langchain.embeddings import HuggingFaceEmbeddings
from sentence_transformers import SentenceTransformer
from sklearn.metrics import ndcg_score
from elasticsearch import helpers
import os
# Elasticsearch settings
ES_HOST = "https://localhost:9200"
ES_INDEX = "cisi_corpus_qwen"
ES_USERNAME = "elastic"
ES_PASSWORD = "vupcln"
# openai_client = OpenAI(api_key="sk-svcacct-IyYS_ma6IBUwqGihFI4623yqlhBrJk_nfyUhEcLk1tTecc6T7VtgBTPec8R4VMeMvQs1rMCstT3BlbkFJOh6PQ23BZAm2lMj6C34fNaF99EdnguaOX6cKRDp65KwTM3-4I4e6IAHgWuphso80JBWdxVIAA")
openai_client = OpenAI(base_url="http://:1234/v1", api_key="")
# Initialize Elasticsearch client
es = Elasticsearch([
    ES_HOST
], http_auth=(ES_USERNAME, ES_PASSWORD), verify_certs=False)

# Initialize embedding model
def get_embedding(text):
    response = (
                openai_client.embeddings.create(
                    input=text, model="qwen2.5-14b-instruct"
                )
                .data[0]
                .embedding
            )
    return response

from RAG_utils.src.hlg_rag_utils import AutoElasticSearchProcessor
from langchain_community.vectorstores.elastic_vector_search import ElasticVectorSearch
from langchain_openai import OpenAIEmbeddings

auto_search = AutoElasticSearchProcessor(
    host=ES_HOST,
    es_config={
        "ssl_verify": {
            "verify_certs": False,
            "http_auth": ("elastic", "vupcln"),
        },
        "index_name": ES_INDEX,
    },
    # emb_model="openai",
    # emb_model_config={"model": "text-embedding-3-small"
    emb_model="openai",
    emb_model_config={"model":"qwen2.5-14b-instruct", "base_url":"http://:1234/v1", "api_key":""},
# Initialize Elasticsearch client}
    # emb_model="huggingface",  # Change to huggingface
    # emb_model_config={
    #     "model_name": "intfloat/e5-small-v2"
    #  },  # Specify MiniLM model
    word_limit=500,
)


def load_data(path):
    import os
    
    #_____________ Read data from CISI.ALL file and store in dictinary ________________
    
    with open(os.path.join(path, 'CISI.ALL')) as f:
        lines = ""
        for l in f.readlines():
            lines += "\n" + l.strip() if l.startswith(".") else " " + l.strip()
        lines = lines.lstrip("\n").split("\n")
 
    doc_set = {}
    doc_id = ""
    doc_text = ""

    for l in lines:
        if l.startswith(".I"):
            doc_id = l.split(" ")[1].strip() 
        elif l.startswith(".X"):
            doc_set[doc_id] = doc_text.lstrip(" ")
            doc_id = ""
            doc_text = ""
        else:
            doc_text += l.strip()[3:] + " " 

    print(f"Number of documents = {len(doc_set)}")
    print(doc_set["1"]) 
    
    
    #_____________ Read data from CISI.QRY file and store in dictinary ________________
    
    with open(os.path.join(path, 'CISI.QRY')) as f:
        lines = ""
        for l in f.readlines():
            lines += "\n" + l.strip() if l.startswith(".") else " " + l.strip()
        lines = lines.lstrip("\n").split("\n")
          
    qry_set = {}
    qry_id = ""
    for l in lines:
        if l.startswith(".I"):
            qry_id = l.split(" ")[1].strip() 
        elif l.startswith(".W"):
            qry_set[qry_id] = l.strip()[3:]
            qry_id = ""

    print(f"\n\nNumber of queries = {len(qry_set)}")    
    print(qry_set["1"]) 
    
    
    #_____________ Read data from CISI.REL file and store in dictinary ________________
    
    rel_set = {}
    with open(os.path.join(path, 'CISI.REL')) as f:
        for l in f.readlines():
            qry_id = l.lstrip(" ").strip("\n").split("\t")[0].split(" ")[0] 
            doc_id = l.lstrip(" ").strip("\n").split("\t")[0].split(" ")[-1]

            if qry_id in rel_set:
                rel_set[qry_id].append(doc_id)
            else:
                rel_set[qry_id] = []
                rel_set[qry_id].append(doc_id)

    print(f"\n\nNumber of mappings = {len(rel_set)}")
    print(rel_set["1"]) 
    
    doc_set = {int(id):doc for (id,doc) in doc_set.items()}
    qry_set = {int(id):qry for (id,qry) in qry_set.items()}
    rel_set = {int(qid):list(map(int, did_lst)) for (qid,did_lst) in rel_set.items()}
    
    return doc_set, qry_set, rel_set

# def save_to_elasticsearch(doc_set):
#     if not es.indices.exists(index=ES_INDEX):
#         es.indices.create(index=ES_INDEX, ignore=400)
    
#     for doc_id, content in doc_set.items():
#         title_embedding = embedding_model.embed_query(content)
#         doc = {
#             "title": content,
#             "title_embedding": title_embedding,
#             "metadata": {
#                 "vector_db_id": "abc",
#                 "doc_id": doc_id
#             }
#         }
#         es.index(index=ES_INDEX, id=doc_id, body=doc)
#         print(f"Document {doc_id} indexed successfully.")
embedding_model = HuggingFaceEmbeddings(model_name="intfloat/e5-small-v2")
def save_to_elasticsearch(doc_set, batch_size=100):
    if not es.indices.exists(index=ES_INDEX):
        es.indices.create(index=ES_INDEX, ignore=400)
    
    actions = []
    for doc_id, content in doc_set.items():
        title_embedding = get_embedding(content)
        # title_embedding = embedding_model.encode(content)
        action = {
            '_index': ES_INDEX,
            '_id': doc_id,
            '_source': {
                "text": content,
                "vector": title_embedding,
                "metadata": {
                    "vector_db_id": "abc",
                    "doc_id": doc_id
                }
            }
        }
        actions.append(action)
        
        if len(actions) >= batch_size:
            helpers.bulk(es, actions)
            actions = []
            print(f"Batch of {batch_size} documents indexed successfully.")
    
    if actions:
        helpers.bulk(es, actions)
        print(f"Final batch of {len(actions)} documents indexed successfully.")

# def calculate_ndcg(relevant_ids, retrieved_ids, top_k=5):
#     # Limit relevant docs to top_k (select the top-k most relevant documents)
#     top_k_relevant = relevant_ids[:top_k]
    
#     # Limit retrieved docs to top_k (you already have the top 5)
#     top_k_retrieved = retrieved_ids[:top_k]
    
#     # Calculate binary relevance for the top_k retrieved docs (1 if relevant, 0 if not)
#     relevance = [1 if doc_id in top_k_relevant else 0 for doc_id in top_k_retrieved]
    
#     # Wrap the relevant and retrieved documents as a list of lists (needed for ndcg_score)
#     relevant = [top_k_relevant]  # List of top-k relevant docs for the query
#     retrieved = [top_k_retrieved]  # List of top-k retrieved docs for the query

#     # Calculate NDCG score
#     return ndcg_score(relevant, retrieved)

# def evaluate_retrieval(qry_set, rel_set, top_k=5):
#     results = []
    
#     for qry_id, query in qry_set.items():
#         retrieved_docs = auto_search.search(query, vector_db_id="abc", top_k=top_k)
#         retrieved_ids = [int(doc.metadata["doc_id"]) for doc in retrieved_docs]
#         relevant_ids = rel_set.get(qry_id, [])
        
#         common_ids = [doc_id for doc_id in retrieved_ids if doc_id in relevant_ids]

#         # If there are fewer than 5 common IDs, randomly select from the original relevant_ids
#         if len(common_ids) < 5:
#             remaining_ids = [doc_id for doc_id in relevant_ids if doc_id not in common_ids]
            
#             # Ensure we don't sample more than the available remaining IDs
#             num_additional_ids = min(5 - len(common_ids), len(remaining_ids))
            
#             additional_ids = random.sample(remaining_ids, num_additional_ids)
#             relevant_ids_limited = common_ids + additional_ids
#         else:
#             relevant_ids_limited = common_ids[:5]

#         # Debugging output for the relevant_ids_limited list
#         print(f"Relevant IDs Limited: {relevant_ids_limited}")

#         # Check if there are no common elements between retrieved_ids and relevant_ids
#         if len(common_ids) == 0:
#             # If no relevant documents are found, set NDCG score to 0
#             ndcg = 0
#         else:
#             # Check if relevant_ids_limited has at least 2 documents for meaningful NDCG computation
#             if len(relevant_ids_limited) > 1:
#                 # Compute NDCG score with the adjusted relevant_ids
#                 ndcg = ndcg_score([relevant_ids_limited], [retrieved_ids])
#             else:
#                 # Return a default value (0) if there's only 1 relevant document
#                 ndcg = 0
#         precision = len(set(retrieved_ids) & set(relevant_ids)) / top_k if relevant_ids else 0
#         recall = len(set(retrieved_ids) & set(relevant_ids)) / len(relevant_ids) if relevant_ids else 0
#         _map = sum([(1 / (idx + 1)) for idx, doc_id in enumerate(retrieved_ids) if doc_id in relevant_ids]) / len(relevant_ids) if relevant_ids else 0
        
#         logging.info(f"Query {qry_id} - Query: {query}")
#         logging.info(f"Query {qry_id} - NDCG@{top_k}: {ndcg}")
#         logging.info(f"Query {qry_id} - MAP@{top_k}: {_map}")
#         logging.info(f"Query {qry_id} - Recall@{top_k}: {recall}")
#         logging.info(f"Query {qry_id} - Precision@{top_k}: {precision}")
        
#         results.append({
#             "query_id": qry_id,
#             "query": query,
#             "ndcg": ndcg,
#             "map": _map,
#             "recall": recall,
#             "precision": precision
#         })
    
#     return results
import logging
from sklearn.metrics import ndcg_score

# def evaluate_retrieval(qry_set, rel_set, top_k=5):
#     total_ndcg, total_map, total_recall, total_precision = 0, 0, 0, 0
#     num_queries = 0  # To keep track of valid queries
    
#     for qry_id, query in qry_set.items():
#         retrieved_docs = auto_search.rerank_search(query, vector_db_id="abc", top_k=10)
#         retrieved_ids = [int(doc.metadata["doc_id"]) for doc in retrieved_docs]
#         relevant_ids = rel_set.get(qry_id, [])
#         while len(retrieved_ids) < 5:
#             retrieved_ids.append(0)
#         while len(relevant_ids) < 5:
#             relevant_ids.append(0)
#         common_ids = [doc_id for doc_id in retrieved_ids if doc_id in relevant_ids]

#         # If there are no common IDs, set ndcg to 0 immediately
#         # if not common_ids:
#         #     ndcg = 0
#         # else:
#         #     # Ensure at most 5 relevant IDs are considered
#         #     relevant_ids_limited = common_ids[:5] if len(common_ids) >= 5 else common_ids + random.sample(
#         #         [doc_id for doc_id in relevant_ids if doc_id not in common_ids], 
#         #         min(5 - len(common_ids), len(relevant_ids) - len(common_ids))
#         #     )

#         #     ndcg = ndcg_score([relevant_ids_limited], [retrieved_ids]) if len(relevant_ids_limited) > 1 else 0
#         if len(common_ids) >= 5:
#             relevant_ids_limited = common_ids[:5]
#         else:
#             remaining_ids = [doc_id for doc_id in relevant_ids if doc_id not in common_ids]
#             num_needed = 5 - len(common_ids)
#             additional_ids = random.sample(remaining_ids, min(num_needed, len(remaining_ids))) if remaining_ids else []

#             relevant_ids_limited = common_ids + additional_ids
#         ndcg = ndcg_score([relevant_ids_limited], [retrieved_ids]) if len(relevant_ids_limited) > 1 else 0    
#         precision = len(set(retrieved_ids) & set(relevant_ids)) / top_k if relevant_ids else 0
#         recall = len(set(retrieved_ids) & set(relevant_ids)) / len(relevant_ids) if relevant_ids else 0
#         _map = sum([(1 / (idx + 1)) for idx, doc_id in enumerate(retrieved_ids) if doc_id in relevant_ids]) / len(relevant_ids) if relevant_ids else 0
        
#         total_ndcg += ndcg
#         total_map += _map
#         total_recall += recall
#         total_precision += precision
#         num_queries += 1

#     # Compute mean values
#     mean_ndcg = total_ndcg / num_queries if num_queries > 0 else 0
#     mean_map = total_map / num_queries if num_queries > 0 else 0
#     mean_recall = total_recall / num_queries if num_queries > 0 else 0
#     mean_precision = total_precision / num_queries if num_queries > 0 else 0

#     logging.info(f"Mean NDCG@{top_k}: {mean_ndcg}")
#     logging.info(f"Mean MAP@{top_k}: {mean_map}")
#     logging.info(f"Mean Recall@{top_k}: {mean_recall}")
#     logging.info(f"Mean Precision@{top_k}: {mean_precision}")

#     return {
#         "mean_ndcg": mean_ndcg,
#         "mean_map": mean_map,
#         "mean_recall": mean_recall,
#         "mean_precision": mean_precision
#     }
import logging
from sklearn.metrics import ndcg_score

def evaluate_retrieval(qry_set, rel_set, top_k=45, retrieve_k=10):
    total_ndcg, total_map, total_recall, total_precision = 0, 0, 0, 0
    num_queries = 0  # Count valid queries
    best_recall = 0  # Track highest recall
    best_recall_qry_id = None  # Track query with best recall
    for qry_id, query in qry_set.items():
        retrieved_docs = auto_search.search(query, vector_db_id="abc", top_k=45)
        retrieved_ids = [doc.metadata["doc_id"] for doc in retrieved_docs]

        relevant_ids = rel_set.get(qry_id, [])

        # Ensure retrieved_ids has at least top_k elements
        # retrieved_ids += [0] * (top_k - len(retrieved_ids)) if len(retrieved_ids) < top_k else []
        # retrieved_ids = retrieved_ids[:top_k]  # Limit to top_k

        # # Remove zeros from relevant_ids to avoid fake matches
        # relevant_ids = [doc_id for doc_id in relevant_ids if doc_id != 0]

        # # Find true common IDs
        # common_ids = [doc_id for doc_id in retrieved_ids if doc_id in relevant_ids]

        # # Ensure relevant_ids_limited has exactly top_k elements
        # if len(common_ids) >= top_k:
        #     relevant_ids_limited = common_ids[:top_k]
        # else:
        #     remaining_ids = [doc_id for doc_id in relevant_ids if doc_id not in common_ids]
        #     num_needed = top_k - len(common_ids)
        #     additional_ids = random.sample(remaining_ids, min(num_needed, len(remaining_ids))) if remaining_ids else []
        #     relevant_ids_limited = common_ids + additional_ids

        # # If still not enough, pad with 0s at the end (avoiding fake common IDs)
        # while len(relevant_ids_limited) < top_k:
        #     relevant_ids_limited.append(0)

        # # Compute NDCG only if we have at least 2 valid (non-zero) relevant documents
        # non_zero_relevant = [x for x in relevant_ids_limited if x != 0]
        # ndcg = ndcg_score([relevant_ids_limited], [retrieved_ids]) if len(non_zero_relevant) > 1 else 0

        precision = len(set(retrieved_ids) & set(relevant_ids)) / len(retrieved_ids) if retrieved_ids else 0
        recall = len(set(retrieved_ids) & set(relevant_ids)) / len(relevant_ids) if relevant_ids else 0
        # total_ndcg += ndcg
        total_recall += recall
        total_precision += precision
        num_queries += 1
        if recall > best_recall:
            best_recall = recall
            best_recall_qry_id = qry_id
    # Compute mean values
    mean_ndcg = total_ndcg / num_queries if num_queries > 0 else 0
    mean_map = total_map / num_queries if num_queries > 0 else 0
    mean_recall = total_recall / num_queries if num_queries > 0 else 0
    mean_precision = total_precision / num_queries if num_queries > 0 else 0

    logging.info(f"Mean NDCG@{top_k}: {mean_ndcg}")
    logging.info(f"Mean MAP@{top_k}: {mean_map}")
    logging.info(f"Mean Recall@{top_k}: {mean_recall}")
    logging.info(f"Mean Precision@{top_k}: {mean_precision}")

    return {
        "mean_ndcg": mean_ndcg,
        "mean_map": mean_map,
        "mean_recall": mean_recall,
        "mean_precision": mean_precision,
        "best_recall": best_recall,
        "best_recall_qry_id": best_recall_qry_id
    }

doc_set, qry_set, rel_set = load_data("./CISI")
save_to_elasticsearch(doc_set)
results = evaluate_retrieval(qry_set, rel_set, top_k=45)
print(results)