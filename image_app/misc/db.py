from motor.motor_asyncio import AsyncIOMotorClient
from const import MONGO_URL, IMG_API_COLLECTION_NAME

client = AsyncIOMotorClient(MONGO_URL)
db = client[IMG_API_COLLECTION_NAME]  # Database name
