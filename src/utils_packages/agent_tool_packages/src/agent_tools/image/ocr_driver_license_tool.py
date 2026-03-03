"""OcrDriverLicenseTool — OCR for driver licenses.

Wraps the dispatch pattern from image_app/img_ocr/router.py (dl_ocr endpoint):
    - Publishes to DL_OCR_CONSUMER_QUEUE
    - Consumer processes Azure Form Recognizer with custom model
    - Consumer updates MongoDB status (no webhook)
    - This tool polls MongoDB for result (MONGODB_POLL strategy)
"""

import json
import os
from io import BytesIO
from typing import Any

from pydantic import BaseModel, Field

from ..abs_interface.result_strategy import ResultStrategy
from ..abs_interface.service_tool import AbstractServiceTool
from ..core.registry import ServiceToolRegistry


class OcrDriverLicenseInput(BaseModel):
    image_id: str = Field(description="UUID of the uploaded image")
    s3_path: str | None = Field(default=None, description="S3 object key (use if image already uploaded)")
    image_url: str | None = Field(default=None, description="Direct URL to the driver license image")


@ServiceToolRegistry.register
class OcrDriverLicenseTool(AbstractServiceTool):
    """Extract fields from a driver license image using OCR."""

    @property
    def name(self) -> str:
        return "ocr_driver_license"

    @property
    def description(self) -> str:
        return (
            "Extract structured fields from a driver license image using OCR. "
            "Supports Japanese driver licenses with custom Azure Form Recognizer model. "
            "Requires image_id (from upload_image) with s3_path, OR a direct image_url. "
            "Processing may take up to 2 minutes. "
            "Returns structured data (name, address, license number, dates, etc.)."
        )

    @property
    def input_schema(self) -> type[BaseModel]:
        return OcrDriverLicenseInput

    @property
    def queue_name(self) -> str:
        return os.getenv("DL_OCR_CONSUMER_QUEUE", "dl_ocr_queue")

    @property
    def result_strategy(self) -> ResultStrategy:
        return ResultStrategy.MONGODB_POLL

    @property
    def timeout(self) -> int:
        return 120

    @property
    def poll_interval(self) -> float:
        return 2.0

    @property
    def poll_config(self) -> dict:
        return {
            "db_name": os.getenv("IMG_API_DB_NAME", ""),
            "collection": os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME", ""),
            "id_field": "image_id",
            "status_field": "ocr_result.dl_ocr_status",
            "done_value": "processed",
        }

    def build_payload(
        self,
        image_id: str,
        s3_path: str | None = None,
        image_url: str | None = None,
        **_,
    ) -> dict:
        """Build payload matching DL OCR Consumer expected format.

        See: consumers/ocr_consumers/driver_license_consumer.py::_process()
        """
        payload = {"image_id": image_id}
        if image_url:
            payload["image_url"] = image_url
        if s3_path:
            payload["s3_path"] = s3_path
        return payload

    def parse_result(self, raw: dict) -> Any:
        """Parse driver license OCR result from MongoDB document.

        Consumer stores result as JSON in S3 at ocr_result.dl_ocr_path.
        """
        ocr_result = raw.get("ocr_result", {})
        s3_json_path = ocr_result.get("dl_ocr_path", "")

        if s3_json_path:
            try:
                from ..core.clients import get_s3_client, get_s3_bucket

                s3 = get_s3_client()
                bucket = get_s3_bucket()
                json_stream = BytesIO()
                s3.download_fileobj(bucket, s3_json_path, json_stream)
                json_stream.seek(0)
                ocr_data = json.loads(json_stream.read().decode("utf-8"))
                return {
                    "status": "completed",
                    "image_id": raw.get("image_id", ""),
                    "ocr_data": ocr_data,
                }
            except Exception as e:
                return {
                    "status": "completed",
                    "image_id": raw.get("image_id", ""),
                    "ocr_s3_path": s3_json_path,
                    "error": f"Could not download OCR result: {str(e)}",
                }

        return {
            "status": "completed",
            "image_id": raw.get("image_id", ""),
            "message": "OCR processing completed but no result path found.",
        }
