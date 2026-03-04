import os
import yaml
from dotenv import load_dotenv

# Load from example.env in this directory (handles both terminal and VSCode debug).
# override=False → already-exported shell vars are not overwritten.
_ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "example.env")
load_dotenv(_ENV_FILE, override=False)

MQ_TYPE = os.getenv("MQ_TYPE")
MQ_BROKER_URL = os.getenv("MQ_BROKER_URL")
HYBRID_OCR_CONSUMER_QUEUE = os.getenv("HYBRID_OCR_CONSUMER_QUEUE")
SECTION_KIE_CONSUMER_QUEUE = os.getenv("SECTION_KIE_CONSUMER_QUEUE")
OCR_CONSUMER_QUEUE = os.getenv("OCR_CONSUMER_QUEUE")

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
SECTION_KIE_CONFIG_PATH = os.getenv("SECTION_KIE_CONFIG_PATH", os.path.join(os.path.dirname(__file__), "config", "section_kie_config.yaml"))


def _expand_env_vars(obj):
    """Recursively substitute ${VAR} patterns in YAML string values."""
    if isinstance(obj, dict):
        return {k: _expand_env_vars(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand_env_vars(i) for i in obj]
    if isinstance(obj, str):
        return os.path.expandvars(obj)
    return obj


def load_pipeline_config(config_path=PIPELINE_CONFIG_PATH):
    with open(config_path, "r") as f:
        return _expand_env_vars(yaml.safe_load(f))


PIPELINE_CONFIG = load_pipeline_config()
SECTION_KIE_CONFIG = load_pipeline_config(SECTION_KIE_CONFIG_PATH)
