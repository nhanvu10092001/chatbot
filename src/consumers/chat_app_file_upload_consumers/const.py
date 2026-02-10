# from dotenv import load_dotenv
# load_dotenv()
import os


# load fife server environment variables
FS_ENDPOINT = os.getenv("FS_ENDPOINT")
FS_ACCESS_KEY = os.getenv("FS_ACCESS_KEY")
FS_SECRET_KEY = os.getenv("FS_SECRET_KEY")
FS_BUCKET = os.getenv("FS_BUCKET")

MQ_TYPE = os.getenv("MQ_TYPE")
MQ_BROKER_URL = os.getenv("MQ_BROKER_URL")
CHAT_APP_FILE_UPLOAD_CONSUMER_QUEUE = os.getenv("CHAT_APP_FILE_UPLOAD_CONSUMER_QUEUE")