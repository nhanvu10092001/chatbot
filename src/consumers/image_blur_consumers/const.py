import os
from dotenv import load_dotenv
load_dotenv()
MQ_TYPE = os.getenv("MQ_TYPE")
# Unified broker URL (RabbitMQ/Kafka). Keep backward compatibility by falling back.
MQ_BROKER_URL = os.getenv("MQ_BROKER_URL")
UPLOAD_CONSUMER_QUEUE = os.getenv("UPLOAD_CONSUMER_QUEUE")
BLURRING_CONSUMER_QUEUE = os.getenv("BLURRING_CONSUMER_QUEUE")

# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")

# DB
MONGO_URL = os.getenv("MONGO_URL")
IMG_API_DB_NAME = os.getenv("IMG_API_DB_NAME")
IMG_API_DB_UPLOAD_COLLECTION_NAME = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME")


# load egoblur model path
FACE_BLUR_MODEL = os.getenv("FACE_BLUR_MODEL")

# load license plate model path
LICENSE_PLACE_BLUR_MODEL = os.getenv("LICENSE_PLACE_BLUR_MODEL")
