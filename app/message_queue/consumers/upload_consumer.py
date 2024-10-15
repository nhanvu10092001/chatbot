from kafka import KafkaConsumer
from app.message_queue.abs_interface.consumer_interface import ConsumerInterface
import json
from motor.motor_asyncio import AsyncIOMotorClient

MONGO_URL = "mongodb://localhost:27017"
COLLECTION_NAME = "img_upload"
client = AsyncIOMotorClient(MONGO_URL)
db = client[COLLECTION_NAME]  # Database name
class UploadConsumer(ConsumerInterface):
    def __init__(self, boostrap_servers, queue_name):
        self.boostrap_servers = boostrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
            queue_name,                                                                         
            bootstrap_servers=boostrap_servers,
            enable_auto_commit=False,  # Disable auto commit to manually control when offsets are committed
            auto_offset_reset="earliest",
            group_id="my-consumer-group",
        )
    def process(self, **kwargs):
        try:
            for message in self.consumer:
                # Process the message (print the message content)
                data= json.loads(message.value.decode('utf-8'))
                image_id = data['image_id']
                s3_path = data['s3_path']
                # print(f"Received message: {s3_path}, {image_id}")
                db.image_upload.insert_one({'image_id': image_id, 's3_path': s3_path})    
                # Manually commit the offset after processing the message
                self.consumer.commit()

        except KeyboardInterrupt:
            print("Consumer interrupted")

        finally:
            # Close the consumer connection
            self.consumer.close()

