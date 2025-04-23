from dotenv import load_dotenv

load_dotenv()
from models.auto_quotation import AutoQuotation
from models.elastic_search import LangchainELCSearch
import os
from openai import OpenAI
from mq import AbstractConsumer
from kafka import KafkaConsumer
import boto3
from PIL import Image
from io import BytesIO
import json
from pymongo import MongoClient
from motor.motor_asyncio import AsyncIOMotorClient

from const import (
    BOOTSTRAP_SERVERS,
    AUTO_QUOTATION_CONSUMER_QUEUE,
    FS_ACCESS_KEY,
    FS_ENDPOINT,
    FS_SECRET_KEY,
    FS_BUCKET,
    MONGO_URL,
    OPENAI_API_KEY,
    CHATBOT_DB_NAME,
    ELASTICSEARCH_HOST,
    ES_INDEX,
    ES_USERNAME,
    ES_PASSWORD,
    OPENAI_API_KEY,
    HLG_VECTOR_DB_ID
)
import traceback
import requests


s3_client = boto3.client(
    "s3",
    endpoint_url=f"http://{FS_ENDPOINT}",
    aws_access_key_id=FS_ACCESS_KEY,
    aws_secret_access_key=FS_SECRET_KEY,
    config=boto3.session.Config(signature_version="s3v4"),
    # region_name="us-east-1"
)
client = MongoClient(MONGO_URL)
# db = client[CHATBOT_DB_NAME]


class AutoQuotationConsumer(AbstractConsumer):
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
        
        self._auto_quotation = AutoQuotation(openai_api_key=OPENAI_API_KEY)
        self._search_engine = LangchainELCSearch(
            elasticsearch_url=ELASTICSEARCH_HOST,
            auth=(ES_USERNAME,ES_PASSWORD),
            index_name=ES_INDEX,
            embedding_api_key=OPENAI_API_KEY,
            vector_db_id= HLG_VECTOR_DB_ID,
        )

    def _process(self, message, **kwargs):

        data = json.loads(message.value.decode("utf-8"))
        # user_id = data["user_id"]
        query = data["query"]
        request_id = data["request_id"]
        processed_s3_path = data["processed_s3_path"]
        rerank = data.get("rerank", False)
        webhook = data.get("webhook", None)
        input_data=(query, rerank)
        search_result = self._search_engine.process(input_data)

        response = self._auto_quotation.process(
            query, search_result=search_result, **kwargs
        )

        processed_auto_quotation = {
            "query": query,
            "response": response,
        }

        quotation_json_stream = BytesIO(
            json.dumps(processed_auto_quotation, indent=4).encode("utf-8")
        )
        quotation_json_stream.seek(0)

        metadata = {
            "Content-Type": "json",
            "description": "The response for auto create quotation",
        }
        s3_client.upload_fileobj(
            quotation_json_stream,
            FS_BUCKET,
            processed_s3_path,
            ExtraArgs={"Metadata": metadata},
        )

        if webhook is not None:
            print("Sending webhook")
            response = requests.post(
                webhook,
                json={
                    "request_id": request_id,
                    "result": {"quotation_s3_path": processed_s3_path},
                },
            )
            print(f"Send done: {response}")


if __name__ == "__main__":
    consumer = AutoQuotationConsumer(BOOTSTRAP_SERVERS, AUTO_QUOTATION_CONSUMER_QUEUE)
    consumer.start()
