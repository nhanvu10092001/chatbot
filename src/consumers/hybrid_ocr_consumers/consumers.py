import os
import gc

from mq import AbstractConsumer
from mq import create_consumer
import json
import numpy as np
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from logs import logger
from io import BytesIO
from misc import s3_client, mongo_db
from PIL import Image

from KIE.schema import JAPANESE_PERMIT_SCHEMA
from field_mapping.field_mapping import field_mapping
from pipeline import OCRKIEPipeline

from const import (
    MQ_TYPE,
    MQ_BROKER_URL,
    HYBRID_OCR_CONSUMER_QUEUE,
    FS_BUCKET,
    IMG_API_DB_UPLOAD_COLLECTION_NAME,
    PIPELINE_CONFIG,
    PIPELINE_CONFIG_PATH,
)

import fitz  # PyMuPDF

def download_image_from_s3(s3_path):
    image_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, s3_path, image_stream)
    image_stream.seek(0)
    return Image.open(image_stream)

def download_file_bytes_from_s3(s3_path):
    file_stream = BytesIO()
    s3_client.download_fileobj(FS_BUCKET, s3_path, file_stream)
    return file_stream.getvalue()

TARGET_WIDTH = 2481
TARGET_HEIGHT = 3509

def pdf_to_images(pdf_bytes, dpi=200):
    """Tách PDF thành list (page_num, numpy array), resize về TARGET_WIDTH x TARGET_HEIGHT"""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages = []
    for i in range(len(doc)):
        pix = doc[i].get_pixmap(dpi=dpi)
        img = Image.open(BytesIO(pix.tobytes("jpeg")))
        img = img.resize((TARGET_WIDTH, TARGET_HEIGHT), Image.LANCZOS)
        pages.append((i + 1, np.array(img)))
    doc.close()
    return pages

class HybridOCRConsumer(AbstractConsumer):
    def __init__(self, mq_broker_url, queue_name):
        self.mq_broker_url = mq_broker_url
        self.queue_name = queue_name
        self.consumer = create_consumer(mq_type=MQ_TYPE, mq_broker_url=mq_broker_url, queue_name=self.queue_name)

        # Đọc prompt từ file
        prompt_path = PIPELINE_CONFIG.get("prompt", "")
        config_dir = os.path.dirname(PIPELINE_CONFIG_PATH)
        prompt_full_path = os.path.join(config_dir, prompt_path)
        with open(prompt_full_path, "r", encoding="utf-8") as f:
            prompt = f.read()

        # Lấy OCR config (inner config, không kèm backend name)
        ocr_config = PIPELINE_CONFIG.get("ocr", {})
        ocr_backend_name = list(ocr_config.keys())[0]
        ocr_backend_config = ocr_config[ocr_backend_name]

        # Khởi tạo pipeline (OCR + KIE + MAP_BBOX)
        self.pipeline = OCRKIEPipeline(
            ocr_config=ocr_backend_config,
            kie_config=PIPELINE_CONFIG.get("kie", {}),
            bbox_mapper_config=PIPELINE_CONFIG.get("bbox_mapper_config", {}),
            prompt=prompt,
            schema=JAPANESE_PERMIT_SCHEMA,
            field_mapping=field_mapping,
            debug_config=PIPELINE_CONFIG.get("debug", {}),
        )
        logger.info("OCRKIEPipeline initialized")

        super().__init__(self.consumer)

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

        return {
            "ocr_output": ocr_output,
        }

    def _process_pdf_pages(self, pages, image_id, extract_fields=None):
        """
        Xử lý nhiều trang PDF với multi-threading cho bước KIE.
        - OCR: tuần tự (PaddleOCR không thread-safe)
        - KIE: song song (API calls)
        - BBox Mapping: tuần tự
        """
        self.pipeline._init_backends()

        # Step 1: OCR tuần tự, giải phóng GPU cache sau mỗi trang
        logger.info(f"Starting OCR for {len(pages)} pages (sequential)")
        ocr_results = {}
        for page_num, image_array in pages:
            img_name = f"{image_id}_page_{page_num}"
            ocr_result = self.pipeline._run_ocr(image_array, img_name)
            ocr_results[page_num] = {
                "image": image_array,
                "image_name": img_name,
                "ocr": ocr_result,
            }
            gc.collect()
            try:
                import paddle
                paddle.device.cuda.empty_cache()
            except Exception:
                pass
            logger.info(f"OCR completed for page {page_num}, GPU cache cleared")

        # Step 2: KIE song song
        logger.info(f"Starting KIE parallel for {len(pages)} pages")
        kie_results = {}
        with ThreadPoolExecutor(max_workers=4) as executor:
            future_to_page = {
                executor.submit(
                    self.pipeline._run_kie,
                    ocr_results[page_num]["image"],
                    ocr_results[page_num]["image_name"],
                    extract_fields,
                ): page_num
                for page_num in ocr_results
            }
            for future in as_completed(future_to_page):
                page_num = future_to_page[future]
                kie_results[page_num] = future.result()
                logger.info(f"KIE completed for page {page_num}")

        # Step 3: BBox Mapping + normalize tuần tự
        all_ocr_output = {}
        for page_num in sorted(ocr_results.keys()):
            image_array = ocr_results[page_num]["image"]
            img_name = ocr_results[page_num]["image_name"]
            ocr_data = ocr_results[page_num]["ocr"]
            kie_data = kie_results[page_num]

            bbox_result = self.pipeline._run_bbox_mapping(
                image=image_array,
                image_name=img_name,
                ocr_words=ocr_data.get("ocr_words", []),
                kie_result=kie_data.get("kie_result", {}),
                extract_fields=extract_fields,
            )

            normalized = self._normalize_output(
                {"bbox_mapping": bbox_result.get("bbox_mapping_result", {})},
                image_array,
                page_num=page_num,
            )
            all_ocr_output.update(normalized["ocr_output"])
            logger.info(f"BBox mapping completed for page {page_num}")

        return all_ocr_output

    def _process(self, message, **kwargs):
        # Lấy dữ liệu từ Broker
        data = json.loads(message.value.decode('utf-8'))
        image_id = data['image_id']
        extract_fields = data.get('extract_fields', None)
        prompt = data.get('prompt', None)
        s3_path = data['s3_path']
        request_id = data['request_id']
        webhook = data.get('webhook', None)
        logger.info(f'Received data from Broker: {data}')

        # Xử lý PDF hoặc ảnh
        if s3_path.lower().endswith(".pdf"):
            logger.info(f'Detected PDF file, splitting into pages: {s3_path}')
            pdf_bytes = download_file_bytes_from_s3(s3_path)
            pages = pdf_to_images(pdf_bytes)
            logger.info(f'PDF split into {len(pages)} pages')
            all_ocr_output = self._process_pdf_pages(pages, image_id, extract_fields=extract_fields)
        else:
            original_image = download_image_from_s3(s3_path)
            logger.info(f'Original image size: {original_image.size}, mode: {original_image.mode}')
            image_array = np.array(original_image)
            result = self.pipeline.run(image=image_array, image_name=image_id, extract_fields=extract_fields, prompt=prompt)
            normalized = self._normalize_output(result, image_array, page_num=1)
            all_ocr_output = normalized["ocr_output"]
            gc.collect()
            try:
                import paddle
                paddle.device.cuda.empty_cache()
            except Exception:
                pass

        logger.info(f'Pipeline completed for image_id: {image_id}')

        # Chuẩn hóa output và lưu vào MongoDB
        ocr_result = {
            "ocr_output": all_ocr_output,
        }
        collection = mongo_db[IMG_API_DB_UPLOAD_COLLECTION_NAME]
        collection.update_one(
            {"image_id": image_id},
            {"$set": {"ocr_result": ocr_result}},
            upsert=True,
        )
        logger.info(f'Result saved to MongoDB for image_id={image_id}')

        # Gọi webhook callback nếu có
        if webhook:
            response = requests.post(
                webhook,
                json={
                    "request_id": request_id,
                    "image_id": image_id,
                    "result": ocr_result,
                },
            )
            logger.info(f'Sent webhook response: {response.status_code}')


if __name__ == "__main__":
    consumer = HybridOCRConsumer(MQ_BROKER_URL, HYBRID_OCR_CONSUMER_QUEUE)
    logger.info("Consumer starting...")
    consumer.start()
