from pymongo import MongoClient
from const import MONGO_URL, MOVIES_RCM_DB_NAME, GENERAL_CHART_COLLECTION_NAME, GENRE_CHART_COLLECTION_NAME, MOVIES_METADATA_COLLECTION_NAME

client = MongoClient(MONGO_URL)
movies_db = client[MOVIES_RCM_DB_NAME]  # Database name
general_chart_collection = movies_db[GENERAL_CHART_COLLECTION_NAME]
genre_chart_collection = movies_db[GENRE_CHART_COLLECTION_NAME]
movies_collection = movies_db[MOVIES_METADATA_COLLECTION_NAME]