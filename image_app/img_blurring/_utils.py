from io import BytesIO
import json

from fastapi.responses import StreamingResponse
from misc.redis import redis_client
from misc.file_storage import s3_client
from const import FS_BUCKET


async def get_redis_result(request_id):
    result_with_timestamp = redis_client.get(request_id)
    if result_with_timestamp:
        result = json.loads(result_with_timestamp).get("result", None)
        if result:
            img_path = result.get("s3_blurred_path", None)
            # Download the processed image from MinIO
            image_stream = BytesIO()
            s3_client.download_fileobj(FS_BUCKET, img_path, image_stream)
            image_stream.seek(0)

            # Stream the processed image back to the user
            return StreamingResponse(image_stream, media_type="image/jpeg")
    return None
