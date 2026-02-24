"""
PaddleOCR Backend implementation
Based on test/ocr_factory.py PaddleOCRBackend pattern
"""
import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np
import yaml
from PIL import Image

from .ocr_backend import OCRBackend


class SuryaBackend(OCRBackend):
    """Surya + OCR backend (detection + recognition)"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config, "surya")
        self.surya_model = None
        self.surya_processor = None
        self.trocr_processor = None
        self.trocr_model = None
        self.model_config = None
        self.config_path = self.config.get("config_path", "config/model_config.yaml")

    def initialize(self):
        """Initialize Surya detection + OCR recognition models from YAML config"""
        if self.initialized:
            return

        try:
            with open(self.config_path, 'r') as f:
                full_config = yaml.safe_load(f)

            ocr_algorithm_config = full_config.get('ocr_algorithm_config', {})
            provider_config = ocr_algorithm_config.get(self.name, {})

            if not provider_config:
                provider_config = {
                    'models': {
                        'detection': {'architecture': 'surya'},
                        'recognition': {
                            'model_name': 'microsoft/trocr-base-printed',
                            'batch_size': 8,
                            'max_length': 64
                        }
                    },
                    'processing': {'confidence_threshold': 0.3}
                }

            self.model_config = provider_config

            import os

            import torch
            from PIL import Image
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel

            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

            try:
                import surya
                from surya.detection import batch_inference
                from surya.model.segformer import load_model, load_processor
            except ImportError as e:
                raise

            self.surya_model = load_model(device=str(device))
            self.surya_processor = load_processor()

            recognition_config = self.model_config.get('models', {}).get('recognition', {})
            if recognition_config:
                model_name = recognition_config.get('model_name', 'microsoft/trocr-base-printed')

                self.trocr_processor = TrOCRProcessor.from_pretrained(model_name)
                self.trocr_model = VisionEncoderDecoderModel.from_pretrained(
                    model_name,
                    use_safetensors=False
                ).to(device)

            self.initialized = True

        except ImportError as e:
            raise
        except Exception as e:
            raise

    def detect_and_recognize(
        self,
        image: np.ndarray,
        image_name: str = "image",
        enable_debug: bool = None,
    ) -> Tuple[List[Dict], float, Dict[str, float]]:
        """
        Detect text using Surya and recognize using OCR model
        """
        import time

        start_time = time.time()

        detection_start = time.time()
        bboxes = self._detect_bboxes_surya(image)
        detection_time = time.time() - detection_start

        recognition_start = time.time()
        words = self._recognize_ocr(image, bboxes)
        recognition_time = time.time() - recognition_start

        total_time = time.time() - start_time
        avg_conf = (sum(w["confidence"] for w in words) / len(words)) if words else 0.0

        timing_info = {
            "detection_time": detection_time,
            "recognition_time": recognition_time,
            "total_time": total_time,
        }

        debug_paths = self._save_debug_visualization(image, words, image_name, enable_debug)
        if debug_paths:
            timing_info["debug_paths"] = debug_paths

        return words, avg_conf, timing_info

    def _detect_bboxes_surya(self, image: np.ndarray) -> List[Dict]:
        """Detect text bounding boxes using Surya v0.1.x API"""
        from PIL import Image
        from surya.detection import batch_inference

        pil_image = Image.fromarray(image)
        h, w = image.shape[:2]

        bboxes = []

        try:
            predictions = batch_inference([pil_image], self.surya_model, self.surya_processor)

            if predictions and len(predictions) > 0:
                page_pred = predictions[0]

                if isinstance(page_pred, dict) and 'bboxes' in page_pred:
                    line_items = page_pred['bboxes']
                elif isinstance(page_pred, list):
                    line_items = page_pred
                else:
                    line_items = []

                for item in line_items:
                    if isinstance(item, (list, tuple)) and len(item) >= 4:
                        x1, y1, x2, y2 = item[:4]

                        if max(x1, y1, x2, y2) > 1.0:
                            x1, y1, x2, y2 = x1 / w, y1 / h, x2 / w, y2 / h

                        bboxes.append({
                            "bbox": [x1, y1, x2, y2],
                            "confidence": 0.8
                        })

        except Exception as e:
            pass

        return bboxes

    def _recognize_ocr(self, image: np.ndarray, bboxes: List[Dict]) -> List[Dict]:
        """Recognize text using OCR model (TrOCR or fallback)"""
        if not self.trocr_model or not self.trocr_processor:
            results = []
            for i, box in enumerate(bboxes):
                results.append({
                    "text": f"detected_text_{i+1}",
                    "bbox": box["bbox"],
                    "confidence": box["confidence"]
                })
            return results

        import torch
        from PIL import Image

        with torch.no_grad():
            recognition_config = self.model_config.get('models', {}).get('recognition', {})
            batch_size = recognition_config.get('batch_size', 8)
            max_length = recognition_config.get('max_length', 64)

            H, W = image.shape[:2]
            batch_crops, batch_indices = [], []
            results: List[Dict] = []
            device = next(self.trocr_model.parameters()).device

            def clean_manga_ocr_text(txt: str) -> str:
                """Clean up Manga-OCR output - remove excessive whitespace between characters"""
                cleaned = txt.strip()
                parts = cleaned.split(' ')
                if len(parts) > 3 and all(len(p) <= 2 for p in parts if p):
                    cleaned = ''.join(parts)
                return cleaned

            def flush_batch():
                """Process batch of crops with TrOCR"""
                if not batch_crops:
                    return
                pixel_values = self.trocr_processor(
                    batch_crops,
                    return_tensors="pt"
                ).pixel_values.to(device)

                gen_ids = self.trocr_model.generate(
                    pixel_values,
                    max_length=max_length
                )
                texts = self.trocr_processor.batch_decode(
                    gen_ids,
                    skip_special_tokens=True
                )

                for j, txt in enumerate(texts):
                    idx = batch_indices[j]
                    det_conf = bboxes[idx]["confidence"]
                    results.append({
                        "text": clean_manga_ocr_text(txt),
                        "bbox": bboxes[idx]["bbox"],
                        "confidence": min(det_conf, 0.9)
                    })

                batch_crops.clear()
                batch_indices.clear()

            for idx, box in enumerate(bboxes):
                x1, y1, x2, y2 = map(float, box["bbox"])
                x1, y1 = int(x1 * W), int(y1 * H)
                x2, y2 = int(x2 * W), int(y2 * H)

                x1, y1 = max(x1, 0), max(y1, 0)
                x2, y2 = min(x2, W), min(y2, H)

                if x2 <= x1 or y2 <= y1:
                    continue

                crop_w, crop_h = x2 - x1, y2 - y1
                if crop_w < 5 or crop_h < 5:
                    continue

                crop = image[y1:y2, x1:x2]
                if crop.size == 0:
                    continue

                pil_img = Image.fromarray(crop)
                if pil_img.mode != "RGB":
                    pil_img = pil_img.convert("RGB")

                batch_crops.append(pil_img)
                batch_indices.append(idx)

                if len(batch_crops) == batch_size:
                    flush_batch()

            flush_batch()
            return results
