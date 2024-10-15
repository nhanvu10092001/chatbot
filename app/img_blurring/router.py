from fastapi import APIRouter, HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from fastapi.responses import StreamingResponse
from pymongo import MongoClient
import gridfs
import io
from app.message_queue.kafka_factory import KafkaFactory

router = APIRouter()
# Connect MongoDB
client = AsyncIOMotorClient("mongodb://localhost:27017")
db = client.mydatabase  # Database name
fs = gridfs.GridFS(db)

# Kafka
bootstrap_servers = "localhost:29092,localhost:39092,localhost:49092"
display_topic = "display_image_topic"

@router.post("/img_blur/{image_id}")
async def request_and_display_image(image_id: str):
    """
    Request the image with the given image_id to be sent to the display_topic
    and return the image as a StreamingResponse.

    Args:
        image_id (str): The id of the image to be displayed.

    Returns:
        StreamingResponse: The requested image.

    Raises:
        HTTPException: If the image is not found in the database.
    """
    producer = KafkaFactory.create_producer()
    producer.send(display_topic, value={"image_id": image_id})
    producer.flush()
    
    # Find image from mongoDB
    file = fs.find_one({"image_id": image_id})
    
    if file:
        return StreamingResponse(io.BytesIO(file.read()), media_type="image/jpeg")
    else:
        return HTTPException(status_code=404, detail="Image not found")
