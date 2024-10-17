import os

MQ_TYPE = os.getenv("MQ_TYPE", "kafka")

# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")

MONGO_URL = os.getenv("MONGO_URL")
IMG_API_COLLECTION_NAME = os.getenv("IMG_API_COLLECTION_NAME")
