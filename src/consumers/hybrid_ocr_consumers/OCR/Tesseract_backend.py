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


class TesseractBackend(OCRBackend):
    """Tesseract OCR backend"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config, "tesseract")

    def initialize(self):
        """Initialize Tesseract"""
        if self.initialized:
            return

        try:
            import pytesseract
            from PIL import Image

            pytesseract.get_tesseract_version()

            self.initialized = True

        except ImportError:
            raise
        except Exception as e:
            raise

    def detect_and_recognize(self, image: np.ndarray, image_name: str = "image", enable_debug: bool = None) -> Tuple[List[Dict], float, Dict[str, float]]:
        """Detect and recognize text using Tesseract"""
        import pytesseract
        from PIL import Image

        start_time = time.time()

        pil_image = Image.fromarray(image)

        lang = self.config.get('language', 'eng')
        oem = self.config.get('oem', 3)
        psm = self.config.get('psm', 6)

        custom_config = f'--oem {oem} --psm {psm}'

        detection_start = time.time()
        data = pytesseract.image_to_data(
            pil_image,
            lang=lang,
            config=custom_config,
            output_type=pytesseract.Output.DICT
        )
        detection_time = time.time() - detection_start

        words = []
        total_confidence = 0
        valid_words = 0

        h, w = image.shape[:2]
        conf_threshold = self.config.get('confidence_threshold', 0.1)

        for i in range(len(data['text'])):
            text = data['text'][i].strip()
            conf_value = data['conf'][i]

            if conf_value is None or conf_value == -1:
                confidence = 0.0
            else:
                confidence = float(conf_value) / 100.0

            if text and confidence > conf_threshold:
                x, y, width, height = data['left'][i], data['top'][i], data['width'][i], data['height'][i]

                x1, y1 = x / w, y / h
                x2, y2 = (x + width) / w, (y + height) / h

                words.append({
                    'text': text,
                    'bbox': [x1, y1, x2, y2],
                    'confidence': confidence
                })

                total_confidence += confidence
                valid_words += 1

        total_time = time.time() - start_time
        avg_confidence = total_confidence / valid_words if valid_words > 0 else 0.0

        timing_info = {
            'detection_time': detection_time,
            'recognition_time': detection_time,
            'total_time': total_time
        }

        debug_paths = self._save_debug_visualization(image, words, image_name, enable_debug)
        if debug_paths:
            timing_info['debug_paths'] = debug_paths

        return words, avg_confidence, timing_info
