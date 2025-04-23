import os

MQ_TYPE = os.getenv("MQ_TYPE", "kafka")
BOOTSTRAP_SERVERS = os.getenv("BOOTSTRAP_SERVERS")
UPLOAD_CONSUMER_QUEUE = os.getenv("UPLOAD_CONSUMER_QUEUE")
AUTO_QUOTATION_CONSUMER_QUEUE = os.getenv("AUTO_QUOTATION_CONSUMER_QUEUE")

# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")

# DB
MONGO_URL = os.getenv("MONGO_URL")
CHATBOT_DB_NAME = os.getenv("CHATBOT_DB_NAME")



# OPENAI API
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Elasticsearch
ELASTICSEARCH_HOST = os.getenv("ELASTICSEARCH_HOST")
ES_INDEX = os.getenv("ES_INDEX")
ES_USERNAME = os.getenv("ES_USERNAME")
ES_PASSWORD = os.getenv("ES_PASSWORD")
HLG_VECTOR_DB_ID= os.getenv("HLG_VECTOR_DB_ID")

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "text-embedding-3-small")