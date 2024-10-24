import os

MQ_TYPE = os.getenv("MQ_TYPE", "kafka")

# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")

MONGO_URL = os.getenv("MONGO_URL")
REDIS_HOST = os.getenv("REDIS_HOST")
REDIS_PORT = os.getenv("REDIS_PORT")
IMG_API_COLLECTION_NAME = os.getenv("IMG_API_COLLECTION_NAME")
FASTAPI_BLUR_WEBHOOK_URL = os.getenv("FASTAPI_BLUR_WEBHOOK_URL")
