from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import traceback
from mq import AbstractConsumer
from kafka import KafkaConsumer
import boto3
from io import BytesIO
import json
from ultralytics import YOLO
from motor.motor_asyncio import AsyncIOMotorClient
from azure.ai.formrecognizer import DocumentAnalysisClient
from azure.core.credentials import AzureKeyCredential
import torch

# Function to download image from MinIO
import numpy as np
import cv2
from io import BytesIO
from const import (
    MONGO_URL,
    BOOTSTRAP_SERVERS,
    DL_OCR_CONSUMER_QUEUE,
    IMG_API_DB_NAME,
    JP_DRIVER_LICENSE_ENDPOINT,
    JP_DRIVER_LICENSE_KEY,
    FS_ENDPOINT,
    FS_ACCESS_KEY,
    FS_SECRET_KEY,
    FS_BUCKET,
    JP_DRIVER_LICENSE_MODEL_ID,
    IMG_API_DB_UPLOAD_COLLECTION_NAME
)

JP_DRIVER_LICENSE_CLIENT = DocumentAnalysisClient(
    endpoint=JP_DRIVER_LICENSE_ENDPOINT,
    credential=AzureKeyCredential(JP_DRIVER_LICENSE_KEY),
)
from ocr_utils.api_utils import (
    string_process
)

# MongoDB configuration
client = AsyncIOMotorClient(MONGO_URL)
db = client[IMG_API_DB_NAME]  # Database name

s3_client = boto3.client(
    "s3",
    endpoint_url=f"http://{FS_ENDPOINT}",
    aws_access_key_id=FS_ACCESS_KEY,
    aws_secret_access_key=FS_SECRET_KEY,
    config=boto3.session.Config(signature_version="s3v4"),
    # region_name="us-east-1"
)


# Kafka consumer configuration
class DLOCRConsumer(AbstractConsumer):
    def __init__(self, bootstrap_servers, queue_name):
        self.bootstrap_servers = bootstrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
            queue_name,
            bootstrap_servers=bootstrap_servers,
            enable_auto_commit=False,  # Disable auto commit to manually control when offsets are committed
            auto_offset_reset="earliest",
            group_id="my-consumer-group",
        )
        self.executor = ThreadPoolExecutor(max_workers=1)

    def _process(self, message, **kwargs):
        """
        Process the messages consumed from Kafka, extract information from the image using OCR,
        and upload the processed OCR result to MinIO (S3) after updating the MongoDB document.

        This function decodes and processes messages, downloads the original image from S3,
        applies OCR to extract information from the image, and determines the class of the image.
        Based on the image class, it processes the OCR results and uploads the processed JSON to MinIO.
        Finally, it updates the MongoDB document with the OCR result path and status for the image_id.
        """
        # Decode and process the message
        data = json.loads(message.value.decode("utf-8"))
        image_id = data["image_id"]
        image_url = data.get("image_url")  # Check for image_url in the incoming message

        if image_url:
            extracted_fields = []
            try:
                poller = JP_DRIVER_LICENSE_CLIENT.begin_analyze_document_from_url(
                    JP_DRIVER_LICENSE_MODEL_ID, image_url
                )
                result = poller.result()

                for idx, document in enumerate(result.documents):
                    for name, field in document.fields.items():
                        field_value = field.value if field.value else field.content
                        if field_value:
                            extracted_fields.append(
                                {
                                    "title": name,
                                    "value": string_process(field_value),
                                }
                            )

            except Exception as E:
                print(f"Error processing driver's license OCR: {E}")
            # Process OCR for driver's license
            dl_ocr_result = extracted_fields
            # Upload the processed OCR result to MinIO
            processed_ocr_path = f"ocr_dl_processed/{image_id}.json"
            ocr_json_stream = BytesIO(
                json.dumps(dl_ocr_result, indent=4).encode("utf-8")
            )
            ocr_json_stream.seek(0)

            # Metadata for the processed OCR result
            ocr_metadata = {
                "Content-Type": "json",
                "description": "OCR result for driver's license JSON file",
            }

            # Upload to MinIO
            s3_client.upload_fileobj(
                ocr_json_stream,
                FS_BUCKET,
                processed_ocr_path,
                ExtraArgs={"Metadata": ocr_metadata},
            )

            # Update MongoDB document for the image
            db[IMG_API_DB_UPLOAD_COLLECTION_NAME].insert_one(
               {
                    "image_id": image_id,
                    "ocr_result": {
                        "dl_ocr_path": processed_ocr_path,  # Path of the uploaded OCR JSON file
                        "dl_ocr_status": "processed",  # Set the status to pending for new entries
                    },
                }
            )

        elif image_id:
            s3_path = data["s3_path"]
            image_byte = download_image_from_s3(s3_path)[1]

            # Extract fields from the driver's license image using OCR
            extracted_fields = []
            try:
                poller = JP_DRIVER_LICENSE_CLIENT.begin_analyze_document(
                    JP_DRIVER_LICENSE_MODEL_ID, image_byte
                )
                result = poller.result()

                for idx, document in enumerate(result.documents):
                    for name, field in document.fields.items():
                        field_value = field.value if field.value else field.content
                        if field_value:
                            extracted_fields.append(
                                {
                                    "title": name,
                                    "value": string_process(field_value),
                                }
                            )

            except Exception as E:
                print(f"Error processing driver's license OCR: {E}")
            # Process OCR for driver's license
            dl_ocr_result = extracted_fields
            # Upload the processed OCR result to MinIO
            processed_ocr_path = f"dl_ocr_processed/{image_id}.json"
            ocr_json_stream = BytesIO(
                json.dumps(dl_ocr_result, indent=4).encode("utf-8")
            )
            ocr_json_stream.seek(0)

            # Metadata for the processed OCR result
            ocr_metadata = {
                "Content-Type": "json",
                "description": "OCR result for driver's license JSON file",
            }

            # Upload to MinIO
            s3_client.upload_fileobj(
                ocr_json_stream,
                FS_BUCKET,
                processed_ocr_path,
                ExtraArgs={"Metadata": ocr_metadata},
            )

            # Update MongoDB document for the image
            db[IMG_API_DB_UPLOAD_COLLECTION_NAME].update_one(
                {"image_id": image_id},
                {
                    "$set": {
                        "ocr_result": {
                            "dl_ocr_path": processed_ocr_path,  # Path of the uploaded OCR JSON file
                            "dl_ocr_status": "processed",  # Set the status to "processed"
                        }
                    }
                }
            )



def download_image_from_s3(s3_path):
    """
    Download an image from S3 and return it as a NumPy array for OpenCV processing.
    """
    # Create an in-memory bytes buffer to download the image
    image_stream = BytesIO()

    # Download the file from S3 into the buffer
    s3_client.download_fileobj(FS_BUCKET, s3_path, image_stream)

    # Move the stream pointer to the beginning
    image_stream.seek(0)

    # Convert the stream to a NumPy array (byte format)
    image_byte = image_stream.read()
    image_stream.seek(0)
    image_array = np.asarray(bytearray(image_stream.read()), dtype=np.uint8)
    # Decode the image using OpenCV (imdecode expects a NumPy array of bytes)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

    # Return the image as a NumPy array for further OpenCV processing
    return image, image_byte


if __name__ == "__main__":
    consumer = DLOCRConsumer(BOOTSTRAP_SERVERS, DL_OCR_CONSUMER_QUEUE)
    consumer.start()
