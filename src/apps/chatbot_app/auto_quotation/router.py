import asyncio
import os
import tempfile
import time
from uuid import uuid4

import boto3
from auto_quotation._utils import get_redis_result
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from langchain_core.messages import AIMessage
from langchain_core.runnables.config import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

# from misc import db
from misc import mq_factory

from .api_models import ChatRequest

router = APIRouter(prefix="/auto_quotation", tags=["AUTO_QUOTATION"])
# Constants
producer = mq_factory.create_producer(queue_name="auto_quotation")

print(producer.bootstrap_servers, producer.queue_name)

s3 = boto3.client(
    "s3",
    endpoint_url=os.getenv("FS_ENDPOINT"),  # API port, not web UI
    aws_access_key_id=os.getenv("FS_ACCESS_KEY"),
    aws_secret_access_key=os.getenv("FS_SECRET_KEY"),
    region_name="us-east-1",
)

@router.post("/chat_with_agent")
async def chat_with_agent(request: ChatRequest):
    # Cấu hình RunnableConfig với thread_id là session_id
    config = RunnableConfig(configurable={"thread_id": request.session_id})
    request_id = f"{str(uuid4())}-{time.time()}"
    
    payload = {
        "config": config,
        "message": request.message,
        "webhook_url": os.getenv("FASTAPI_QUOTATION_WEBHOOK_URL"),
        "request_id": request_id
    }

    # gửi request đến hàng đợi Kafka
    producer.send(value = payload)

    for _ in range(60):
        res = await get_redis_result(request_id)
        if res:
            return res
        await asyncio.sleep(1)
    raise HTTPException(detail="Processed image not found", status_code=400)

async def to_stream(response):
    async for chunk in response:
        if isinstance(chunk[0], AIMessage):
            yield chunk[0].content
