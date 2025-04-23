import os

MQ_TYPE = os.getenv("MQ_TYPE", "kafka")
UPLOAD_CONSUMER_QUEUE = os.getenv("UPLOAD_CONSUMER_QUEUE")
BLURRING_CONSUMER_QUEUE = os.getenv("BLURRING_CONSUMER_QUEUE")
RE_INV_OCR_CONSUMER_QUEUE = os.getenv("RE_INV_OCR_CONSUMER_QUEUE")
DL_OCR_CONSUMER_QUEUE = os.getenv("DL_OCR_CONSUMER_QUEUE")

# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")
S3_ROOT_PATH = os.getenv("S3_ROOT_PATH")

# DB
MONGO_URL = os.getenv("MONGO_URL")
REDIS_HOST = os.getenv("REDIS_HOST")
REDIS_PORT = os.getenv("REDIS_PORT")
IMG_API_DB_NAME = os.getenv("IMG_API_DB_NAME")
IMG_API_DB_UPLOAD_COLLECTION_NAME = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME")
MOVIES_RCM_DB_NAME = os.getenv("MOVIES_RCM_DB_NAME")
GENERAL_CHART_COLLECTION_NAME = os.getenv("GENERAL_CHART_COLLECTION_NAME")
GENRE_CHART_COLLECTION_NAME = os.getenv("GENRE_CHART_COLLECTION_NAME")
MOVIES_METADATA_COLLECTION_NAME = os.getenv("MOVIES_METADATA_COLLECTION_NAME")
RCM_COLLECTION_NAME = os.getenv("RCM_COLLECTION_NAME")
MOVIELENS_COLLECTION_NAME = os.getenv("MOVIELENS_COLLECTION_NAME")
MOVIES_METADATA_COLLECTION_NAME = os.getenv("MOVIES_METADATA_COLLECTION_NAME")
USER_FEATURES_COLLECTION_NAME = os.getenv("USER_FEATURES_COLLECTION_NAME")

# webhook
FASTAPI_BLUR_WEBHOOK_URL = os.getenv("FASTAPI_BLUR_WEBHOOK_URL")
RESULT_EXPIRY_TIME = os.getenv("RESULT_EXPIRY_TIME", 600)

# userinformation
OCCUPATIONS = os.getenv("OCCUPATIONS", "").split(",")
OCCUPATIONS = [occupation.strip() for occupation in OCCUPATIONS]


def parse_env_dict(env_value):
    """Convert a string in 'key:value|key:value' format to a dictionary."""
    if not env_value:
        return {}
    return dict(item.split(":") for item in env_value.split("|"))


# Retrieve and parse the mappings
GENDER_INDEX_BY_NAME = {
    k: int(v) for k, v in parse_env_dict(os.getenv("GENDER_INDEX_BY_NAME", "")).items()
}
AGE_INDEX_BY_NAME = {
    int(k): int(v)
    for k, v in parse_env_dict(os.getenv("AGE_INDEX_BY_NAME", "")).items()
}
