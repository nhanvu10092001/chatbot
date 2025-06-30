import os

from motor.motor_asyncio import AsyncIOMotorClient

client = AsyncIOMotorClient(os.getenv('MONGO_URL'))
db = client[os.getenv('IMG_API_DB_NAME')]  # Database name
