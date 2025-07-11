import json
import os
from io import BytesIO
from typing import List
from uuid import uuid4

import boto3
import fitz
import openpyxl
import requests
from dotenv import load_dotenv
from elasticsearch import Elasticsearch
from kafka import KafkaConsumer
from langchain_core.documents import Document
from motor.motor_asyncio import AsyncIOMotorClient
from mq import AbstractConsumer
from PIL import Image
from pptx import Presentation
from sentence_transformers import SentenceTransformer
from transformers import pipeline

from .context_extractor import AutoDataExtraction

load_dotenv()

s3 = boto3.client(
    "s3",
    endpoint_url=os.getenv("FS_ENDPOINT"),  # API port, not web UI
    aws_access_key_id=os.getenv("FS_ACCESS_KEY"),
    aws_secret_access_key=os.getenv("FS_SECRET_KEY"),
    region_name="us-east-1",
)

def read_file_from_minio(key: str) -> BytesIO:
    response = s3.get_object(Bucket = os.getenv("FS_BUCKET"), Key = key)
    
    return BytesIO(response["Body"].read())

class ElasticEmbeddingConsumer(AbstractConsumer):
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
        # Decode and process the message
        data = json.loads(message.value.decode("utf-8"))
        request_id = data['request_id']
        webhook = data['webhook_url']
        
        excel_bytes = read_file_from_minio(data["data_file_key"])
        pdf_bytes = None
        pptx_bytes = None
        
        for key in data["context_file_keys"]:
            if key.endswith(".pdf"):
                pdf_bytes = read_file_from_minio(key)
            elif key.endswith(".pptx"):
                pptx_bytes = read_file_from_minio(key)

        try:
            extractor = AutoDataExtraction(
                excel_file_bytes=excel_bytes,
                pdf_file_bytes=pdf_bytes,
                pptx_file_bytes=pptx_bytes,
                save_dir="./src/consumers/chat_app_file_upload_consumers/tmp",  
                use_open_ai=True,
                is_summary=False
            )
            
            result = extractor.extract()
            document = Document(
                page_content=f"{result.text_extraction_result_openai} \n {result.pdf_extraction_result_openai}",
                metadata={"pricing": json.dumps(result.excel_extraction_result)},
            )
            if webhook:
                response = requests.post(
                    webhook, 
                    json = {
                        "request_id": request_id,
                        "result": document
                    }
                )
                print(f"Send done: {response}")
        except Exception as e:
            print(f"[✗] Error in LLM or webhook: {e}")
            
if __name__ == "__main__":
    print("Consumer starting...") 
    consumer = ElasticEmbeddingConsumer(os.getenv("BOOTSTRAP_SERVERS"), os.getenv("AUTO_QUOTATION_UPLOAD_QUEUE"))
    consumer.start()
