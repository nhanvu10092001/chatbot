import json
import os
from datetime import datetime
from fastapi import APIRouter, HTTPException
from misc.redis import redis_client
from datetime import datetime
import json
from const import RESULT_EXPIRY_TIME


router = APIRouter(prefix = "/image_app", tags=["WEBHOOK"])
@router.post("/webhook")
async def webhook(data: dict):
    """
    Webhook endpoint for FastAPI to receive results from the message queue.

    Args:
    - data (dict): The data received from the message queue, containing the request_id and result.

    Returns:
    - dict: A dictionary containing the request_id and a status of "success".

    Raises:
    - HTTPException: If the received data is invalid.
    """
    request_id = data.get("request_id")
    result = data.get("result")

    if not request_id or not result:
        raise HTTPException(status_code=400, detail="Invalid data received")

    # Add a timestamp to the result
    timestamp = datetime.utcnow().isoformat()

    # Combine the result with the timestamp
    result_with_timestamp = {"result": result, "timestamp": timestamp}

    # Store result in Redis
    redis_client.set(
        request_id, json.dumps(result_with_timestamp), ex=RESULT_EXPIRY_TIME
    )  # Store for 10 minutes

    return {"status": "success", "request_id": request_id}
