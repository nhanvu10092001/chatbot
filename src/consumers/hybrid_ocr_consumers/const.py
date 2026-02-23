import os
import yaml
from dotenv import load_dotenv
load_dotenv()

MQ_TYPE = os.getenv("MQ_TYPE")
MQ_BROKER_URL = os.getenv("MQ_BROKER_URL")
HYBRID_OCR_CONSUMER_QUEUE = os.getenv("HYBRID_OCR_CONSUMER_QUEUE")

# FILE STORAGE
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")

# DB
MONGO_URL = os.getenv("MONGO_URL")
IMG_API_DB_NAME = os.getenv("IMG_API_DB_NAME")
IMG_API_DB_UPLOAD_COLLECTION_NAME = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME")

# PIPELINE CONFIG
PIPELINE_CONFIG_PATH = os.getenv("PIPELINE_CONFIG_PATH", os.path.join(os.path.dirname(__file__), "config", "config.yaml"))

def load_pipeline_config(config_path=PIPELINE_CONFIG_PATH):
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

PIPELINE_CONFIG = load_pipeline_config()
