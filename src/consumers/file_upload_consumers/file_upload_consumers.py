import os
from typing import List
from mq import AbstractConsumer
from kafka import KafkaConsumer
import boto3
from PIL import Image
from io import BytesIO
import PyPDF2
import openpyxl
import torch
from transformers import pipeline
from sentence_transformers import SentenceTransformer
from elasticsearch import Elasticsearch
import json
from motor.motor_asyncio import AsyncIOMotorClient
from const import (
    BOOTSTRAP_SERVERS,
    FS_ACCESS_KEY,
    FS_ENDPOINT,
    FS_SECRET_KEY,
    FS_BUCKET,
    ELASTICSEARCH_HOST,
    ELASTICSEARCH_INDEX,
    ELASTICSEARCH_USERNAME,
    ELASTICSEARCH_PASSWORD,
    FILE_UPLOAD_CONSUMER_QUEUE
)
import requests

# MongoDB configuration

s3_client = boto3.client(
    "s3",
    endpoint_url=f"http://{FS_ENDPOINT}",
    aws_access_key_id=FS_ACCESS_KEY,
    aws_secret_access_key=FS_SECRET_KEY,
    config=boto3.session.Config(signature_version="s3v4"),
    # region_name="us-east-1"
)
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
es_client = Elasticsearch(
            [ELASTICSEARCH_HOST],
            http_auth=(ELASTICSEARCH_USERNAME, ELASTICSEARCH_PASSWORD),
            verify_certs=False
        )
# Kafka consumer configuration
class FileUploadConsumer(AbstractConsumer):
    def __init__(self, bootstrap_servers, queue_name):
        self.bootstrap_servers = bootstrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
            queue_name,
            bootstrap_servers=bootstrap_servers,
            enable_auto_commit=False,  # Disable auto commit to manually control when offsets are committed
            auto_offset_reset="earliest",
            group_id="file-upload-consumer-group",
        )
    def _process(self, message, **kwargs):
        # Decode and process the message
        data = json.loads(message.value.decode("utf-8"))
        file_id = data["file_id"]
        s3_path = data["s3_path"]
        file_type= data["file_type"]

        # Download the original image from S3
        file_stream = download_file_from_s3(s3_path)

        if 'spreadsheetml.sheet' in file_type:
            content = read_excel_to_text(file_stream)
        elif 'pdf' in file_type:
            content = process_pdf(file_stream)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")
        embeddings = embedding_model.encode(content, convert_to_tensor=True).tolist()
        
        es_data = {
            "file_id": file_id,
            "s3_path": s3_path,
            "file_type": "xlsx",
            "embedding": embeddings  # Store embedding as dense vector
        }
        # Define the path for the processed image in MinIO, using the same image_id
        # Save the processed image to a stream to upload to MinIO
        es_client.index(index=ELASTICSEARCH_INDEX, id=file_id, document=es_data)


# Function to download image from MinIO
def download_file_from_s3(s3_path):
    """
    Downloads a file from S3 and returns a file-like object.
    The file can be of any format such as PDF, XLSX, or DOCX.
    
    :param s3_path: Path to the file in the S3 bucket
    :return: BytesIO object containing the file content
    """
    file_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, s3_path, file_stream)
    file_stream.seek(0)
    return file_stream



def process_pdf(file_stream):
    device = 0 if torch.cuda.is_available() else -1
    model_name = "facebook/bart-large-cnn"
    # Initialize the summarization model
    summarizer = pipeline("summarization", model=model_name, device=device)

    # Extract text from the PDF
    reader = PyPDF2.PdfReader(file_stream)
    text = "".join([page.extract_text() for page in reader.pages if page.extract_text()])

    # Split the text into manageable chunks of 1000 characters each
    chunk_size = 1000
    chunks = [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]
    input_lengths = [len(chunk.split()) for chunk in chunks]

    # You can take the length of the first chunk (or process all chunks) to determine max_length
    # In this case, we'll just use the first chunk as an example.
    max_length = max(15, int(input_lengths[0] * 0.5))  # Set max_length to 50% of input length

    # Summarize each chunk individually
    chunk_summaries = [summarizer(chunk, max_length=max_length, do_sample=False)[0]['summary_text'] for chunk in chunks]

    # Combine chunk summaries into a single summary and summarize again
    combined_summary = " ".join(chunk_summaries)
    final_summary = summarizer(combined_summary, do_sample=False)[0]['summary_text']

    return final_summary

def read_excel_to_text(file_path: str, start_row: int = 4) -> List[str]:
    """
    Read an Excel file and convert its rows into text representations for embedding.

    Each row corresponds to a hierarchical element of the data, and the text output
    preserves all the properties such as name, description, UI effort, and API effort.
    """
    wb = openpyxl.load_workbook(file_path)
    ws = wb.active

    embedding_texts = []
    for row in ws.iter_rows(min_row=start_row):
        # Extract row data
        level = row[0].value  # Assuming level is in the first column
        name = row[1].value
        desc = row[2].value
        ui_effort = row[3].value
        api_effort = row[4].value

        if name:  # Skip rows without a name
            # Create a text representation for each row
            text_representation = (
                f"Level: {level if level is not None else 'N/A'}, "
                f"Name: {name}, "
                f"Description: {desc if desc else 'No description'}, "
                f"UI Effort: {ui_effort if ui_effort else 'N/A'}, "
                f"API Effort: {api_effort if api_effort else 'N/A'}"
            )
            embedding_texts.append(text_representation)

    return "\n".join(embedding_texts)


if __name__ == "__main__":
    consumer = FileUploadConsumer(BOOTSTRAP_SERVERS, FILE_UPLOAD_CONSUMER_QUEUE)
    consumer.start()
