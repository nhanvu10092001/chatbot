import gc
import json
from io import BytesIO

import fitz  # PyMuPDF
import numpy as np
import requests
from PIL import Image

from mq import AbstractConsumer, create_consumer
from logs import logger
from misc import s3_client, mongo_db

from OCR import OCRFactory

from const import (
    MQ_TYPE,
    MQ_BROKER_URL,
    FS_BUCKET,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    PIPELINE_CONFIG,
    OCR_CONSUMER_QUEUE,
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


def normalize_bboxes(words, img_width, img_height, page_num):
    """Convert absolute pixel bboxes to relative coordinates [0,1]."""
    result = []
    for word in words:
        bbox = word.get("bbox", [])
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

        result.append({
            "text": word.get("text", ""),
            "confidence": word.get("confidence", 0.0),
            "bounding_box": {"pageNumber": page_num, "polygon": polygon},
        })
    return result


class OCRConsumer(AbstractConsumer):
    def __init__(self, mq_broker_url, queue_name):
        self.mq_broker_url = mq_broker_url
        self.queue_name = queue_name
        self.consumer = create_consumer(
            mq_type=MQ_TYPE,
            mq_broker_url=mq_broker_url,
            queue_name=self.queue_name,
        )

        ocr_config = PIPELINE_CONFIG.get("ocr", {})
        ocr_backend_name = list(ocr_config.keys())[0]
        ocr_backend_config = ocr_config[ocr_backend_name]

        self.ocr_backend = OCRFactory.create_backend(ocr_backend_name, config=ocr_backend_config)
        logger.info(f"OCRConsumer initialized with backend '{ocr_backend_name}'")

        super().__init__(self.consumer)

    def _run_ocr(self, image_array, image_name):
        words, avg_confidence, _ = self.ocr_backend.detect_and_recognize(
            image_array, image_name=image_name, enable_debug=False
        )
        return words, avg_confidence

    def _process(self, message, **kwargs):
        data = json.loads(message.value.decode("utf-8"))
        image_id = data["image_id"]
        s3_path = data["s3_path"]
        request_id = data["request_id"]
        webhook = data.get("webhook")

        logger.info(f"Received: image_id={image_id}, s3_path={s3_path}")

        all_words = []

        if s3_path.lower().endswith(".pdf"):
            pdf_bytes = download_file_bytes_from_s3(s3_path)
            pages = pdf_to_images(pdf_bytes)
            logger.info(f"PDF split into {len(pages)} pages")

            for page_num, image_array in pages:
                img_height, img_width = image_array.shape[:2]
                img_name = f"{image_id}_page_{page_num}"
                words, confidence = self._run_ocr(image_array, img_name)
                all_words.extend(normalize_bboxes(words, img_width, img_height, page_num))
                gc.collect()
                try:
                    import paddle
                    paddle.device.cuda.empty_cache()
                except Exception:
                    pass
                logger.info(f"OCR done page {page_num}/{len(pages)}, words={len(words)}, confidence={confidence:.3f}")
        else:
            original_image = download_image_from_s3(s3_path)
            image_array = np.array(original_image)
            img_height, img_width = image_array.shape[:2]
            words, confidence = self._run_ocr(image_array, image_id)
            all_words = normalize_bboxes(words, img_width, img_height, page_num=1)
            gc.collect()
            try:
                import paddle
                paddle.device.cuda.empty_cache()
            except Exception:
                pass
            logger.info(f"OCR done: words={len(words)}, confidence={confidence:.3f}")

        logger.info(f"OCR completed for image_id={image_id}, total_words={len(all_words)}")

        ocr_result = {"ocr_output": all_words}

        collection = mongo_db[IMG_API_DB_UPLOAD_COLLECTION_NAME]
        collection.update_one(
            {"image_id": image_id},
            {"$set": {"ocr_only_result": ocr_result}},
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
    consumer = OCRConsumer(MQ_BROKER_URL, OCR_CONSUMER_QUEUE)
    logger.info("OCRConsumer starting...")
    consumer.start()
