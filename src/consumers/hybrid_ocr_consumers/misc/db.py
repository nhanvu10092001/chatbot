from pymongo import MongoClient
from const import MONGO_URL, IMG_API_DB_NAME

client = MongoClient(MONGO_URL)
mongo_db = client[IMG_API_DB_NAME]
