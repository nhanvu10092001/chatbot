import os
from dotenv import load_dotenv
load_dotenv()

MQ_TYPE = os.getenv("MQ_TYPE")
# Unified broker URL (RabbitMQ/Kafka). Keep backward compatibility by falling back.
MQ_BROKER_URL = os.getenv("MQ_BROKER_URL")
IMG_UPLOAD_CONSUMER_QUEUE = os.getenv("IMG_UPLOAD_CONSUMER_QUEUE")



# DB
MONGO_URL = os.getenv("MONGO_URL")
IMG_API_DB_NAME = os.getenv("IMG_API_DB_NAME")
IMG_API_DB_UPLOAD_COLLECTION_NAME = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME")