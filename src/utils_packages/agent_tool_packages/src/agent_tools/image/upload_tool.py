"""UploadImageTool — Upload an image to S3 and register in the system.

Wraps the pattern from image_app/img_upload/router.py:
    - Uploads file to S3 (MinIO)
    - Publishes metadata to UPLOAD_CONSUMER_QUEUE
    - Consumer saves metadata to MongoDB
    - Fire-and-forget: returns image_id + s3_path immediately
"""

import os
from io import BytesIO
from typing import Any
from uuid import uuid4

import requests
from pydantic import BaseModel, Field

from ..abs_interface.result_strategy import ResultStrategy
from ..abs_interface.service_tool import AbstractServiceTool
from ..core.registry import ServiceToolRegistry


class UploadImageInput(BaseModel):
    image_url: str = Field(
        description="URL of the image to download and upload to internal storage. "
        "The image will be fetched from this URL and stored in S3/MinIO."
    )


@ServiceToolRegistry.register
class UploadImageTool(AbstractServiceTool):
    """Upload an image from a URL to internal S3 storage."""

    @property
    def name(self) -> str:
        return "upload_image"

    @property
    def description(self) -> str:
        return (
            "Upload an image from a URL to internal storage (S3/MinIO). "
            "This is typically the FIRST step before using blur_image or OCR tools. "
            "Input: image URL. "
            "Returns: image_id and s3_path needed for subsequent processing tools."
        )

    @property
    def input_schema(self) -> type[BaseModel]:
        return UploadImageInput

    @property
    def queue_name(self) -> str:
        return os.getenv("UPLOAD_CONSUMER_QUEUE", "upload_queue")

    @property
    def result_strategy(self) -> ResultStrategy:
        return ResultStrategy.FIRE_AND_FORGET

    async def pre_dispatch(self, image_url: str, **_) -> dict:
        """Download image from URL and upload to S3.

        Same pattern as image_app/img_upload/router.py::upload_image
        """
        from ..core.clients import get_s3_client, get_s3_bucket

        # Download image from URL
        resp = requests.get(image_url, timeout=30)
        resp.raise_for_status()
        file_bytes = BytesIO(resp.content)

        # Generate ID and upload to S3
        image_id = str(uuid4())
        s3_root = os.getenv("S3_FILE_ROOT_PATH", "img_upload")
        s3_path = f"{s3_root}/{image_id}"

        s3 = get_s3_client()
        bucket = get_s3_bucket()
        metadata = {
            "Content-Type": "image/jpeg",
            "description": "Image uploaded via agent tool",
        }
        s3.upload_fileobj(file_bytes, bucket, s3_path, ExtraArgs={"Metadata": metadata})

        return {"image_id": image_id, "s3_path": s3_path}

    def build_payload(self, image_id: str, s3_path: str, **_) -> dict:
        """Build payload matching UploadConsumer expected format.

        See: consumers/img_upload_consumers/consumers.py::_process()
        Expected keys: s3_path, image_id
        """
        return {
            "s3_path": s3_path,
            "image_id": image_id,
        }

    def parse_result(self, raw: dict) -> Any:
        """Return the image_id and s3_path for use in subsequent tools."""
        return {
            "status": "uploaded",
            "image_id": raw.get("image_id", ""),
            "s3_path": raw.get("s3_path", ""),
            "message": "Image uploaded successfully. Use image_id and s3_path with blur_image or OCR tools.",
        }
