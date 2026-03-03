from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient
from const import MONGO_URL, IMG_API_DB_NAME, MOVIES_RCM_DB_NAME

# Async MongoDB client (for image_app)
async_client = AsyncIOMotorClient(MONGO_URL)
db = async_client[IMG_API_DB_NAME]

# # Sync MongoDB client (for movies_rcm_app)
# sync_client = MongoClient(MONGO_URL)
# movies_db = sync_client[MOVIES_RCM_DB_NAME]
