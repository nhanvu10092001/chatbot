# from dotenv import load_dotenv
# load_dotenv()
import json
import os
from io import BytesIO

import requests
from langchain_core.documents import Document
from mq import AbstractConsumer
from mq import create_consumer
from misc import s3_client
from .context_extractor import AutoDataExtraction
from const import (
    MQ_TYPE,
    CHAT_APP_FILE_UPLOAD_CONSUMER_QUEUE,
)



def read_file_from_minio(key: str) -> BytesIO:
    response = s3_client.get_object(Bucket = os.getenv("FS_BUCKET"), Key = key)
    
    return BytesIO(response["Body"].read())

class ElasticEmbeddingConsumer(AbstractConsumer):
    def __init__(self, mq_broker_url, queue_name):
        self.mq_broker_url = mq_broker_url
        self.queue_name = queue_name
        self.consumer = create_consumer(mq_type=MQ_TYPE, mq_broker_url=mq_broker_url, queue_name=self.queue_name)
        super().__init__(self.consumer)
    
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
                save_dir="./chat_app_file_upload_consumers/tmp",  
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
    consumer = ElasticEmbeddingConsumer(MQ_TYPE, CHAT_APP_FILE_UPLOAD_CONSUMER_QUEUE)
    consumer.start()
