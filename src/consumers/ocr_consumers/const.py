import os
# from dotenv import load_dotenv
# load_dotenv()
MQ_TYPE = os.getenv("MQ_TYPE", "kafka")
BOOTSTRAP_SERVERS = os.getenv("BOOTSTRAP_SERVERS")
UPLOAD_CONSUMER_QUEUE = os.getenv("UPLOAD_CONSUMER_QUEUE")
RE_INV_OCR_CONSUMER_QUEUE = os.getenv("RE_INV_OCR_CONSUMER_QUEUE")
DL_OCR_CONSUMER_QUEUE = os.getenv("DL_OCR_CONSUMER_QUEUE")

# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")

# DB
MONGO_URL = os.getenv("MONGO_URL")
IMG_API_DB_NAME = os.getenv("IMG_API_DB_NAME")
IMG_API_DB_UPLOAD_COLLECTION_NAME = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME")

# OCR
DI_KEY = os.getenv("DI_KEY")
DI_ENDPOINT = os.getenv("DI_ENDPOINT")
JP_DRIVER_LICENSE_ENDPOINT = os.getenv("JP_DRIVER_LICENSE_ENDPOINT")
JP_DRIVER_LICENSE_KEY = os.getenv("JP_DRIVER_LICENSE_KEY")
YOLO_MODEL = os.getenv("YOLO_MODEL")
DEVICE = os.getenv("DEVICE")
MAPPING_FILE = os.getenv("MAPPING_FILE")
JP_DRIVER_LICENSE_MODEL_ID = os.getenv(
    "JP_DRIVER_LICENSE_MODEL_ID", "jp-driver-license"
)