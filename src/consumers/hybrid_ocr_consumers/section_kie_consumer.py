import gc
import json
import os
from io import BytesIO

import fitz  # PyMuPDF
import numpy as np
import requests
from PIL import Image

from mq import AbstractConsumer, create_consumer
from logs import logger
from misc import s3_client, mongo_db

from pipeline import SectionKIEPipeline

from const import (
    MQ_TYPE,
    MQ_BROKER_URL,
    FS_BUCKET,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    SECTION_KIE_CONFIG,
    SECTION_KIE_CONSUMER_QUEUE,
)

TARGET_WIDTH = 2481
TARGET_HEIGHT = 3509


def download_image_from_s3(s3_path):
    stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, s3_path, stream)
    stream.seek(0)
    return Image.open(stream)


def download_file_bytes_from_s3(s3_path):
    stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, s3_path, stream)
    return stream.getvalue()


def pdf_to_images(pdf_bytes, dpi=200):
    """Split PDF into list of (page_num, numpy array)."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages = []
    for i in range(len(doc)):
        pix = doc[i].get_pixmap(dpi=dpi)
        img = Image.open(BytesIO(pix.tobytes("jpeg")))
        img = img.resize((TARGET_WIDTH, TARGET_HEIGHT), Image.LANCZOS)
        pages.append((i + 1, np.array(img)))
    doc.close()
    return pages


class SectionKIEConsumer(AbstractConsumer):
    def __init__(self, mq_broker_url, queue_name):
        self.mq_broker_url = mq_broker_url
        self.queue_name = queue_name
        self.consumer = create_consumer(
            mq_type=MQ_TYPE,
            mq_broker_url=mq_broker_url,
            queue_name=self.queue_name,
        )

        # Pipeline map: backend name → initialized pipeline
        self._pipelines: dict = {}

        # Eagerly load the default backend so model is ready before first request
        default_backend = SECTION_KIE_CONFIG.get("kie", {}).get("backend", "layoutxlm")
        logger.info(f"Pre-loading default backend '{default_backend}' at startup...")
        self._get_pipeline(default_backend)
        logger.info(f"Default backend '{default_backend}' ready.")

        super().__init__(self.consumer)

    def _get_pipeline(self, backend: str = "layoutxlm") -> SectionKIEPipeline:
        """Init pipeline per backend type (eager on first call, cached after)."""
        if backend not in self._pipelines:
            cfg = SECTION_KIE_CONFIG
            ocr_algo = cfg.get("ocr_algorithm_config", {})
            ocr_backend_name = ocr_algo.get("provider", "paddleocr")
            ocr_backend_config = ocr_algo.get(ocr_backend_name, {})

            kie_cfg = dict(cfg.get("kie", {}))
            kie_cfg["backend"] = backend

            pipeline = SectionKIEPipeline(
                ocr_config=ocr_backend_config,
                kie_config=kie_cfg,
                section_config=cfg.get("section", {}),
                ocr_backend_name=ocr_backend_name,
                debug_config=cfg.get("debug", {}),
            )
            # Load OCR + KIE models now, not on first request
            pipeline._init_backends()
            self._pipelines[backend] = pipeline
            logger.info(f"SectionKIEPipeline ready: backend={backend}")

        return self._pipelines[backend]

    def _normalize_output(self, result, image_array, page_num=1):
        img_height, img_width = image_array.shape[:2]
        bbox_mapping = result.get("bbox_mapping", {})

        ocr_output = {}
        for field_key, field_data in bbox_mapping.items():
            value = field_data.get("value", "")
            bbox = field_data.get("bbox", [])
            if not value or not bbox:
                continue

            if len(bbox) == 4:
                x1 = round(int(bbox[0]) / img_width, 5)
                y1 = round(int(bbox[1]) / img_height, 5)
                x2 = round(int(bbox[2]) / img_width, 5)
                y2 = round(int(bbox[3]) / img_height, 5)
                polygon = [x1, y1, x2, y1, x2, y2, x1, y2]
            else:
                polygon = []
                for i, v in enumerate(bbox):
                    if i % 2 == 0:
                        polygon.append(round(int(v) / img_width, 5))
                    else:
                        polygon.append(round(int(v) / img_height, 5))

            ocr_output[field_key] = {
                "content": value,
                "bounding_boxes": [{"pageNumber": page_num, "polygon": polygon}],
            }

        return {"ocr_output": ocr_output}

    def _process(self, message, **kwargs):
        data = json.loads(message.value.decode("utf-8"))
        image_id = data["image_id"]
        s3_path = data["s3_path"]
        request_id = data["request_id"]
        webhook = data.get("webhook")
        backend = data.get("backend", "layoutxlm")

        logger.info(f"Received: image_id={image_id}, backend={backend}")

        pipeline = self._get_pipeline(backend)
        all_ocr_output = {}

        if s3_path.lower().endswith(".pdf"):
            pdf_bytes = download_file_bytes_from_s3(s3_path)
            pages = pdf_to_images(pdf_bytes)
            logger.info(f"PDF split into {len(pages)} pages")

            for page_num, image_array in pages:
                img_name = f"{image_id}_page_{page_num}"
                result = pipeline.run(image=image_array, image_name=img_name)
                normalized = self._normalize_output(result, image_array, page_num=page_num)
                all_ocr_output.update(normalized["ocr_output"])
                gc.collect()
                logger.info(f"Done page {page_num}/{len(pages)}")
        else:
            original_image = download_image_from_s3(s3_path)
            image_array = np.array(original_image)
            result = pipeline.run(image=image_array, image_name=image_id)
            normalized = self._normalize_output(result, image_array, page_num=1)
            all_ocr_output = normalized["ocr_output"]
            gc.collect()

        logger.info(f"Pipeline completed for image_id={image_id}, fields={len(all_ocr_output)}")
        logger.info(f"Result: {json.dumps(all_ocr_output, ensure_ascii=False, indent=2)}")

        ocr_result = {"ocr_output": all_ocr_output}
        collection = mongo_db[IMG_API_DB_UPLOAD_COLLECTION_NAME]
        collection.update_one(
            {"image_id": image_id},
            {"$set": {"ocr_result": ocr_result}},
            upsert=True,
        )
        logger.info(f"Result saved to MongoDB for image_id={image_id}")

        if webhook:
            response = requests.post(
                webhook,
                json={
                    "request_id": request_id,
                    "image_id": image_id,
                    "result": ocr_result,
                },
            )
            logger.info(f"Webhook sent: {response.status_code}")


if __name__ == "__main__":
    consumer = SectionKIEConsumer(MQ_BROKER_URL, SECTION_KIE_CONSUMER_QUEUE)
    logger.info("SectionKIEConsumer starting...")
    consumer.start()
