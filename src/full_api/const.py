import os
from dotenv import load_dotenv

load_dotenv()

# ==================== Database (PostgreSQL) ====================
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/")

# ==================== JWT ====================
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "super-secret-key-change-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_ACCESS_TOKEN_EXPIRE_MINUTES = os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", 30)

# ==================== CORS ====================
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")

# ==================== FastAPI ====================
FASTAPI_HOST = os.getenv("FASTAPI_HOST", "0.0.0.0")
FASTAPI_PORT = os.getenv("FASTAPI_PORT", 8000)

# ==================== S3 / File Storage ====================
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")
S3_FILE_ROOT_PATH = os.getenv("S3_FILE_ROOT_PATH")
S3_ROOT_PATH = os.getenv("S3_ROOT_PATH")

# ==================== Message Queue ====================
MQ_TYPE = os.getenv("MQ_TYPE", "kafka")
MQ_BROKER_URL = os.getenv("MQ_BROKER_URL")

# ==================== Redis ====================
REDIS_HOST = os.getenv("REDIS_HOST")
REDIS_PORT = os.getenv("REDIS_PORT")

# ==================== MongoDB ====================
MONGO_URL = os.getenv("MONGO_URL")
IMG_API_DB_NAME = os.getenv("IMG_API_DB_NAME")
IMG_API_DB_UPLOAD_COLLECTION_NAME = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME")

# ==================== Chatbot App ====================
AUTO_QUOTATION_PORT = os.getenv("AUTO_QUOTATION_PORT", 8000)
FASTAPI_QUOTATION_WEBHOOK_URL = os.getenv("FASTAPI_QUOTATION_WEBHOOK_URL")
FILE_UPLOAD_CONSUMER_QUEUE = os.getenv("FILE_UPLOAD_CONSUMER_QUEUE")
HLG_VECTOR_DB_ID = os.getenv("HLG_VECTOR_DB_ID")
AUTO_QUOTATION_BUCKET_PATH = os.getenv("AUTO_QUOTATION_BUCKET_PATH")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY")


# ==================== Image App ====================
UPLOAD_CONSUMER_QUEUE = os.getenv("UPLOAD_CONSUMER_QUEUE")
BLURRING_CONSUMER_QUEUE = os.getenv("BLURRING_CONSUMER_QUEUE")
RE_INV_OCR_CONSUMER_QUEUE = os.getenv("RE_INV_OCR_CONSUMER_QUEUE")
DL_OCR_CONSUMER_QUEUE = os.getenv("DL_OCR_CONSUMER_QUEUE")
FASTAPI_BLUR_WEBHOOK_URL = os.getenv("FASTAPI_BLUR_WEBHOOK_URL")
RESULT_EXPIRY_TIME = os.getenv("RESULT_EXPIRY_TIME", 600)

# ==================== Movies RCM App ====================
MOVIES_RCM_DB_NAME = os.getenv("MOVIES_RCM_DB_NAME")
GENERAL_CHART_COLLECTION_NAME = os.getenv("GENERAL_CHART_COLLECTION_NAME")
GENRE_CHART_COLLECTION_NAME = os.getenv("GENRE_CHART_COLLECTION_NAME")
MOVIES_METADATA_COLLECTION_NAME = os.getenv("MOVIES_METADATA_COLLECTION_NAME")
RCM_COLLECTION_NAME = os.getenv("RCM_COLLECTION_NAME")
MOVIELENS_COLLECTION_NAME = os.getenv("MOVIELENS_COLLECTION_NAME")
USER_FEATURES_COLLECTION_NAME = os.getenv("USER_FEATURES_COLLECTION_NAME")

OCCUPATIONS = os.getenv("OCCUPATIONS", "").split(",")
OCCUPATIONS = [occupation.strip() for occupation in OCCUPATIONS]


def parse_env_dict(env_value):
    """Convert a string in 'key:value|key:value' format to a dictionary."""
    if not env_value:
        return {}
    return dict(item.split(":") for item in env_value.split("|"))


GENDER_INDEX_BY_NAME = {
    k: int(v) for k, v in parse_env_dict(os.getenv("GENDER_INDEX_BY_NAME", "")).items()
}
AGE_INDEX_BY_NAME = {
    int(k): int(v)
    for k, v in parse_env_dict(os.getenv("AGE_INDEX_BY_NAME", "")).items()
}
