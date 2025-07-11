import json

from fastapi.responses import StreamingResponse
from misc.redis import redis_client
async def get_redis_result(request_id):
    result_with_timestamp = redis_client.get(request_id)
    if result_with_timestamp:
        result = json.loads(result_with_timestamp).get("result", None)
        
        return StreamingResponse(result, media_type="text/plain")
    return None
