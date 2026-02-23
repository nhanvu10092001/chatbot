"""
PaddleOCR Backend implementation
Based on test/ocr_factory.py PaddleOCRBackend pattern
"""
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image
from paddleocr import PaddleOCR

from .ocr_backend import OCRBackend


class PaddleOCRBackend(OCRBackend):
    """PaddleOCR backend"""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config or {}, "paddleocr")
        self.ocr = None

    def initialize(self):
        """Initialize PaddleOCR"""
        if self.initialized:
            return

        try:
            # Get model configuration
            detection_config = self.config.get('models', {}).get('detection', {})
            recognition_config = self.config.get('models', {}).get('recognition', {})

            # Initialize PaddleOCR
            paddle_kwargs = {
                'lang': self.config.get('language', 'japan'),
                'use_doc_orientation_classify': False,
                'use_doc_unwarping': False,
                'use_textline_orientation': False,
                'device': self.config.get('device', 'gpu')
            }

            # Add model paths if specified
            if detection_config.get('model_type'):
                paddle_kwargs['det_model_dir'] = detection_config.get('model_type')
            if recognition_config.get('model_name'):
                paddle_kwargs['rec_model_dir'] = recognition_config.get('model_name')

            self.ocr = PaddleOCR(**paddle_kwargs)

            self.initialized = True
            print(f"[INFO] {self.name} initialized successfully")

        except ImportError:
            print("[ERROR] PaddleOCR not installed. Install with: pip install paddlepaddle paddleocr")
            raise
        except Exception as e:
            print(f"[ERROR] Failed to initialize {self.name}: {e}")
            raise

    def detect_and_recognize(
        self,
        image: np.ndarray,
        image_name: str = "image",
        enable_debug: bool = None
    ) -> Tuple[List[Dict], float, Dict[str, float], List]:
        """Detect and recognize text using PaddleOCR

        Returns:
            Tuple of (words, avg_confidence, timing_info, raw_results)
        """
        start_time = time.time()

        # Run OCR
        detection_start = time.time()
        raw_results = None
        try:
            if hasattr(self.ocr, 'predict'):
                raw_results = self.ocr.predict(image)
            else:
                raw_results = self.ocr.ocr(image)
        except Exception as e:
            print(f"[ERROR] PaddleOCR prediction failed: {e}")
            raw_results = None
        detection_time = time.time() - detection_start

        words = []
        total_confidence = 0.0

        # Handle empty results
        if not raw_results:
            return [], 0.0, {'detection_time': detection_time, 'total_time': time.time() - start_time}

        # Normalize result structure
        if isinstance(raw_results, list):
            res = raw_results[0]
        else:
            res = raw_results

        if isinstance(res, dict) and "res" in res:
            res = res["res"]

        rec_texts = res.get("rec_texts", [])
        rec_scores = res.get("rec_scores", [])
        rec_boxes = res.get("rec_boxes", None)

        if rec_boxes is not None:
            for text, score, box in zip(rec_texts, rec_scores, rec_boxes):
                if len(box) < 4:
                    continue
                x1, y1, x2, y2 = box[:4]
                confidence = float(score) if score is not None else 0.0

                words.append({
                    "text": text,
                    "bbox": [x1, y1, x2, y2],
                    "confidence": confidence,
                })
                total_confidence += confidence

        total_time = time.time() - start_time
        avg_confidence = total_confidence / len(words) if words else 0.0

        timing_info = {
            "detection_time": detection_time,
            "total_time": total_time,
        }

        
        if enable_debug:
            self.save_debug_visualization(
                './debug',
                raw_results,
                image_name
            )

        return words, avg_confidence, timing_info


    def save_debug_visualization(
        self,
        debug_folder_path: str,
        raw_results: List,
        image_name: str = "image"
    ) -> None:
        """Save debug visualization using PaddleOCR built-in methods

        Args:
            debug_folder_path: Path to debug folder
            raw_results: Raw PaddleOCR results from detect_and_recognize
            image_name: Name for saved files
        """
        if not raw_results:
            return

        date_str = datetime.now().strftime("%d-%m-%Y")
        save_folder_path = os.path.join(debug_folder_path, date_str, 'OCR', image_name)
        os.makedirs(save_folder_path, exist_ok=True)

        for res in raw_results:
            res.save_to_json(save_path=os.path.join(save_folder_path, f"{image_name}.json"))
            res.save_to_img(save_path=os.path.join(save_folder_path, f"{image_name}.png"))

        print(f"[DEBUG] Saved OCR visualization for: {image_name}")
