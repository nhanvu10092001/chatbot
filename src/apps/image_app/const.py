import os
# from dotenv import load_dotenv
# load_dotenv()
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
S3_FILE_ROOT_PATH = os.getenv("S3_FILE_ROOT_PATH")

# DB
MONGO_URL = os.getenv("MONGO_URL")
REDIS_HOST = os.getenv("REDIS_HOST")
REDIS_PORT = os.getenv("REDIS_PORT")
IMG_API_DB_NAME = os.getenv("IMG_API_DB_NAME")
IMG_API_DB_UPLOAD_COLLECTION_NAME = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME")

# webhook
FASTAPI_BLUR_WEBHOOK_URL = os.getenv("FASTAPI_BLUR_WEBHOOK_URL")
RESULT_EXPIRY_TIME = os.getenv("RESULT_EXPIRY_TIME", 600)


