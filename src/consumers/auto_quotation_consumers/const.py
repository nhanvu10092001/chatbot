import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / ".env")

MQ_TYPE = os.getenv("MQ_TYPE", "kafka")
MQ_BROKER_URL = os.getenv("MQ_BROKER_URL")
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
ELASTICSEARCH_INDEX = os.getenv("ELASTICSEARCH_INDEX")
ELASTICSEARCH_USERNAME = os.getenv("ELASTICSEARCH_USERNAME")
ELASTICSEARCH_PASSWORD = os.getenv("ELASTICSEARCH_PASSWORD")

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "text-embedding-3-small")

# MCP sever
MCP_SEVER_URL=os.getenv("MCP_SEVER_URL")


# postgres db
DATA_BASE_URL=os.getenv("DATA_BASE_URL")