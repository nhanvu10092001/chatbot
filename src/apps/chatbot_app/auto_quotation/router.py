import asyncio
from datetime import datetime
from io import BytesIO
import json
from openai import OpenAI
import time
from uuid import uuid4
from auto_quotation._utils import get_redis_result
from fastapi import BackgroundTasks
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from misc import redis_client
# from misc import db
from misc import s3_client
from misc import mq_factory
from auto_quotation.api_models import AutoQuotationInput
from const import (
    AUTO_QUOTATION_CONSUMER_QUEUE,
    FS_BUCKET,
    FASTAPI_QUOTATION_WEBHOOK_URL,
)



router = APIRouter(prefix="/auto_quotation", tags=["AUTO_QUOTATION"])
# Constants
producer = mq_factory.create_producer(queue_name=AUTO_QUOTATION_CONSUMER_QUEUE)


@router.post("/gen/")
async def auto_quotation(
    auto_quotation_inp: AutoQuotationInput, background_tasks: BackgroundTasks
):
    
    """
    Send image ID to message queue for processing.

    Args:
    - img_blur_inp (ImageBlurInput): The input to the API with image ID and sync flag
    - background_tasks (BackgroundTasks): The background tasks object

    Returns:
    - JSONResponse: The response with status code 200 or 404

    Raises:
    - HTTPException: If the image ID is not found in the database
    """
    query = auto_quotation_inp.query
    rerank = auto_quotation_inp.rerank
    # Generate a unique request ID from image ID and time
    request_id = f"{str(uuid4())}-{time.time()}"
    processed_s3_path = f"auto_quotation/{request_id}.json"
    
        
    payload = {
        "request_id": request_id,
        "query": query,
        "rerank": rerank,
        "processed_s3_path": processed_s3_path,
    }

    if auto_quotation_inp.syn:
        # add webhook
        payload["webhook"] = FASTAPI_QUOTATION_WEBHOOK_URL

    # Send message to Kafka
    producer.send(value=payload)
    

        
    
    if auto_quotation_inp.syn:
        # Wait for the result for up to 60 seconds
        for _ in range(60):
            res = await get_redis_result(request_id)
            if res:
                return res
            await asyncio.sleep(1)
        raise HTTPException(detail="Processed image not found", status_code=400)
        pass
    else:
        return JSONResponse(content="Image was sent for processing", status_code=200)
    
