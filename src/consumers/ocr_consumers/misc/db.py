from motor.motor_asyncio import AsyncIOMotorClient
from const import MONGO_URL, IMG_API_DB_NAME

client = AsyncIOMotorClient(MONGO_URL)
mongo_db = client[IMG_API_DB_NAME]  # Database name
