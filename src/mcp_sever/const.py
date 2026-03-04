import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")
AUTO_QUOTATION_BUCKET_PATH = os.getenv("AUTO_QUOTATION_BUCKET_PATH")

# DB
MONGO_URL = os.getenv("MONGO_URL")
CHATBOT_DB_NAME = os.getenv("CHATBOT_DB_NAME")



# OPENAI API
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Elasticsearch
ELASTICSEARCH_URL = os.getenv("ELASTICSEARCH_URL")
ELASTICSEARCH_INDEX = os.getenv("ELASTICSEARCH_INDEX")
ELASTICSEARCH_USERNAME = os.getenv("ELASTICSEARCH_USERNAME")
ELASTICSEARCH_PASSWORD = os.getenv("ELASTICSEARCH_PASSWORD")
ELASTICSEARCH_CA_CERT = os.getenv("ELASTICSEARCH_CA_CERT")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "text-embedding-3-small")

# MCP sever
MCP_SEVER_URL=os.getenv("MCP_SEVER_URL")

# FastAPI (UI)
FASTAPI_HOST=os.getenv("FASTAPI_HOST")
FASTAPI_PORT=os.getenv("FASTAPI_PORT")
SAMPLE_EST_FILE_PATH=os.getenv("SAMPLE_EST_FILE_PATH")
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY")