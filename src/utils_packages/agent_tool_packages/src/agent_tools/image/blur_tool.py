"""BlurTool — Blur faces and license plates in an image.

Wraps the dispatch pattern from image_app/img_blurring/router.py:
    - Publishes to BLURRING_CONSUMER_QUEUE
    - Consumer processes ego_blur → webhooks result to Redis
    - This tool polls Redis for result (REDIS_POLL strategy)
"""

import os
from typing import Any

from pydantic import BaseModel, Field

from ..abs_interface.result_strategy import ResultStrategy
from ..abs_interface.service_tool import AbstractServiceTool
from ..core.registry import ServiceToolRegistry


class BlurInput(BaseModel):
    image_id: str = Field(description="UUID of the uploaded image (from upload_image tool)")
    s3_path: str = Field(description="S3 object key of the image (from upload_image tool)")


@ServiceToolRegistry.register
class BlurTool(AbstractServiceTool):
    """Blur faces and license plates in an image using ego_blur models."""

    @property
    def name(self) -> str:
        return "blur_image"

    @property
    def description(self) -> str:
        return (
            "Blur faces and license plates in an image for privacy protection. "
            "Requires image_id and s3_path from a previous upload_image call. "
            "Processing takes a few seconds. "
            "Returns the S3 path of the blurred image."
        )

    @property
    def input_schema(self) -> type[BaseModel]:
        return BlurInput

    @property
    def queue_name(self) -> str:
        return os.getenv("BLURRING_CONSUMER_QUEUE", "blurring_queue")

    @property
    def result_strategy(self) -> ResultStrategy:
        return ResultStrategy.REDIS_POLL

    @property
    def webhook_url(self) -> str | None:
        return os.getenv("FASTAPI_BLUR_WEBHOOK_URL")

    @property
    def timeout(self) -> int:
        return 60

    def build_payload(self, image_id: str, s3_path: str, **_) -> dict:
        """Build payload matching BlurringConsumer expected format.

        See: consumers/image_blur_consumers/consumer.py::_process()
        Expected keys: s3_path, image_id, request_id (injected), webhook (injected)
        """
        return {
            "s3_path": s3_path,
            "image_id": image_id,
        }

    def parse_result(self, raw: dict) -> Any:
        """Parse the blurred image result.

        Consumer webhooks: {"request_id": ..., "result": {"s3_blurred_path": "..."}}
        After Redis poll, raw = {"s3_blurred_path": "..."}
        """
        from ..core.clients import get_s3_client, get_s3_bucket

        s3_blurred_path = raw.get("s3_blurred_path", "")
        download_url = ""
        if s3_blurred_path:
            try:
                s3 = get_s3_client()
                bucket = get_s3_bucket()
                download_url = s3.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": bucket, "Key": s3_blurred_path},
                    ExpiresIn=3600,
                )
            except Exception:
                download_url = ""

        return {
            "status": "completed",
            "s3_blurred_path": s3_blurred_path,
            "download_url": download_url,
            "message": "Image has been blurred successfully. Use the download_url to view/download the blurred image.",
        }
