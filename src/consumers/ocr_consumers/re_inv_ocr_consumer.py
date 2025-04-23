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
import httpx
from const import (
    MONGO_URL,
    BOOTSTRAP_SERVERS,
    RE_INV_OCR_CONSUMER_QUEUE,
    IMG_API_DB_NAME,
    DI_KEY,
    DI_ENDPOINT,
    JP_DRIVER_LICENSE_ENDPOINT,
    JP_DRIVER_LICENSE_KEY,
    FS_ENDPOINT,
    FS_ACCESS_KEY,
    FS_SECRET_KEY,
    FS_BUCKET,
    MODEL_LINK,
    DEVICE,
    MAPPING_FILE,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
)

if MAPPING_FILE:
    try:
        MAPPING_INVOICE = pd.read_excel(MAPPING_FILE, header=0, sheet_name="Invoice")
    except Exception as E:
        traceback.print_exc()
        MAPPING_INVOICE = pd.DataFrame()
    try:
        MAPPING_RECEIPT = pd.read_excel(MAPPING_FILE, header=0, sheet_name="Receipt")
    except Exception as E:
        traceback.print_exc()
        MAPPING_RECEIPT = pd.DataFrame()
else:
    MAPPING_INVOICE = pd.DataFrame()
    MAPPING_RECEIPT = pd.DataFrame()
if DEVICE == "cuda" and torch.cuda.is_available():
    torch.cuda.set_device(0)
    MODEL = YOLO(MODEL_LINK)
    MODEL.to(device=DEVICE)
else:
    MODEL = YOLO(MODEL_LINK)


DI_CLIENT = DocumentAnalysisClient(
    endpoint=DI_ENDPOINT, credential=AzureKeyCredential(DI_KEY)
)
JP_DRIVER_LICENSE_CLIENT = DocumentAnalysisClient(
    endpoint=JP_DRIVER_LICENSE_ENDPOINT,
    credential=AzureKeyCredential(JP_DRIVER_LICENSE_KEY),
)
from ocr_utils.api_utils import (
    get_image_class_name,
    get_in4_from_fields,
    make_ocr,
    make_ocr_url,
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
class REINVOCRConsumer(AbstractConsumer):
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

    def _process(self, message, **kwargs):
        """
        Process the messages consumed from Kafka, extract information from the image using OCR,
        and upload the processed OCR result to MinIO (S3) after updating the MongoDB document.

        This function decodes and processes messages, downloads the original image from S3,
        applies OCR to extract information from the image, and determines the class of the image.
        Based on the image class, it processes the OCR results and uploads the processed JSON to MinIO.
        Finally, it updates the MongoDB document with the OCR result path and status for the image_id.

        Raises:
            KeyboardInterrupt: If the consumer is interrupted during message processing.

        Returns:
            None
        """
        # Decode and process the message
        data = json.loads(message.value.decode("utf-8"))

        # Extract fields from the message
        image_id = data.get("image_id")
        image_url = data.get("image_url")  # Check for image_url in the incoming message
        language = data["language"]

        # Check if the image source is a URL or an ID
        if image_url:
            with httpx.Client() as client:
                response = client.get(image_url)
                response.raise_for_status()  # Raise an error for bad responses
                image_byte = response.content  # Get the raw bytes of the image
                img_array = np.asarray(bytearray(image_byte), dtype=np.uint8)
                image = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
                image_class = get_image_class_name(MODEL(image)[0].probs.top1)
                if image_class == "receipt":
                    receipts = make_ocr_url(DI_CLIENT, "receipt", image_url)
                    if not receipts.documents or not receipts.documents[0].fields:
                        invoices = make_ocr_url(DI_CLIENT, "invoice", image_url)
                        if not invoices.documents or not invoices.documents[0].fields:
                            response = []  # No information found
                        else:
                            fields = invoices.documents[0].fields
                            response = get_in4_from_fields(
                                fields, language, MAPPING_INVOICE
                            )
                    else:
                        fields = receipts.documents[0].fields
                        response = get_in4_from_fields(
                            fields, language, MAPPING_RECEIPT
                        )

                else:
                    invoices = make_ocr_url(DI_CLIENT, "invoice", image_url)
                    if not invoices.documents or not invoices.documents[0].fields:
                        receipts = make_ocr_url(DI_CLIENT, "receipt", image_url)
                        if not receipts.documents or not receipts.documents[0].fields:
                            response = []  # No information found
                        else:
                            fields = receipts.documents[0].fields
                            response = get_in4_from_fields(
                                fields, language, MAPPING_RECEIPT
                            )
                    else:
                        fields = invoices.documents[0].fields
                        response = get_in4_from_fields(
                            fields, language, MAPPING_INVOICE
                        )

            # Prepare the OCR result JSON for uploading to MinIO (S3)
            ocr_json = json.dumps(response, indent=4)
            processed_ocr_path = f"ocr_inv_rec_processed/{image_id}.json"
            ocr_json_stream = BytesIO(ocr_json.encode("utf-8"))
            ocr_json_stream.seek(0)

            ocr_metadata = {
                "Content-Type": "json",
                "description": "OCR result JSON file",
            }

            # Upload the processed JSON to MinIO (S3)
            s3_client.upload_fileobj(
                ocr_json_stream,
                FS_BUCKET,
                processed_ocr_path,
                ExtraArgs={"Metadata": ocr_metadata},
            )
            db[IMG_API_DB_UPLOAD_COLLECTION_NAME].insert_one(
                {
                    "image_id": image_id,
                    "ocr_result": {
                        "re_inv_ocr_path": processed_ocr_path,  # Path of the uploaded OCR JSON file
                        "re_inv_ocr_status": "processed",  # Set the status to pending for new entries
                    },
                }
            )

        elif image_id:
            # Image processing for image_id (existing logic)
            s3_path = data["s3_path"]

            # Download the original image from S3
            image, image_byte = download_image_from_s3(s3_path)
            image_class = get_image_class_name(MODEL(image)[0].probs.top1)
            # Process the image by applying the OCR

            if image_class == "receipt":
                receipts = make_ocr(DI_CLIENT, "receipt", image_byte)
                if not receipts.documents or not receipts.documents[0].fields:
                    invoices = make_ocr(DI_CLIENT, "invoice", image_byte)
                    if not invoices.documents or not invoices.documents[0].fields:
                        response = []  # No information found
                    else:
                        fields = invoices.documents[0].fields
                        response = get_in4_from_fields(
                            fields, language, MAPPING_INVOICE
                        )
                else:
                    fields = receipts.documents[0].fields
                    response = get_in4_from_fields(fields, language, MAPPING_RECEIPT)

            else:
                invoices = make_ocr(DI_CLIENT, "invoice", image_byte)
                if not invoices.documents or not invoices.documents[0].fields:
                    receipts = make_ocr(DI_CLIENT, "receipt", image_byte)
                    if not receipts.documents or not receipts.documents[0].fields:
                        response = []  # No information found
                    else:
                        fields = receipts.documents[0].fields
                        response = get_in4_from_fields(
                            fields, language, MAPPING_RECEIPT
                        )
                else:
                    fields = invoices.documents[0].fields
                    response = get_in4_from_fields(fields, language, MAPPING_INVOICE)

            # Prepare the OCR result JSON for uploading to MinIO (S3)
            ocr_json = json.dumps(response, indent=4)
            processed_ocr_path = f"ocr_inv_rec_processed/{image_id}.json"
            ocr_json_stream = BytesIO(ocr_json.encode("utf-8"))
            ocr_json_stream.seek(0)

            # Metadata for the processed OCR result
            ocr_metadata = {
                "Content-Type": "json",
                "description": "OCR result JSON file",
            }

            # Upload the processed JSON to MinIO (S3)
            s3_client.upload_fileobj(
                ocr_json_stream,
                FS_BUCKET,
                processed_ocr_path,
                ExtraArgs={"Metadata": ocr_metadata},
            )
            db[IMG_API_DB_UPLOAD_COLLECTION_NAME].update_one(
                {"image_id": image_id},  # Find the document with this image_id
                {
                    "$set": {
                        "ocr_result": {
                            "re_inv_ocr_path": processed_ocr_path,  # Path of the uploaded OCR JSON file
                            "re_inv_ocr_status": "processed",  # Set the status to "processed"
                        }
                    }
                },
            )


# Function to download image from MinIO
import numpy as np
import cv2
from io import BytesIO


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
    consumer = REINVOCRConsumer(BOOTSTRAP_SERVERS, RE_INV_OCR_CONSUMER_QUEUE)
    consumer.start()
