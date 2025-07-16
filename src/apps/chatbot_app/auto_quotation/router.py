import asyncio
import time
from uuid import uuid4

from .api_utils import get_redis_result
from fastapi import APIRouter, HTTPException
from langchain_core.messages import AIMessage
from langchain_core.runnables.config import RunnableConfig
from misc import mq_factory
from .api_models import ChatRequest
from const import (
    FASTAPI_QUOTATION_WEBHOOK_URL,
)

from logs import logger
router = APIRouter(prefix="/auto_quotation", tags=["AUTO_QUOTATION"])
# Constants
producer = mq_factory.create_producer(queue_name="auto_quotation")
logger.info("Producer created with queue name: auto_quotation")


@router.post("/chat_with_agent")
async def chat_with_agent(request: ChatRequest):
    config = RunnableConfig(configurable={"thread_id": request.session_id})
    request_id = f"{str(uuid4())}-{time.time()}"
    logger.info(f"Chat api request_id: {request_id} Message: {request.message}")
    payload = {
        "config": config,
        "message": request.message,
        "webhook_url": FASTAPI_QUOTATION_WEBHOOK_URL,
        "request_id": request_id,
    }

    # gửi request đến hàng đợi Kafka
    producer.send(value=payload)

    logger.info(f"Sent request to Kafka with request_id: {request_id}")
    for _ in range(60):
        logger.info(f"Waiting for response from Redis with request_id: {request_id}")
        res = await get_redis_result(request_id)
        if res:
            logger.info(f"Received response from Redis with request_id: {request_id}")
            return res
        await asyncio.sleep(1)
    raise HTTPException(detail="Processed image not found", status_code=400)





async def to_stream(response):
    async for chunk in response:
        if isinstance(chunk[0], AIMessage):
            yield chunk[0].content
