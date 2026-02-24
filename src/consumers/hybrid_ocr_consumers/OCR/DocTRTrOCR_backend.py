import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np
import yaml
from PIL import Image

from .ocr_backend import OCRBackend


class DocTRTrOCRBackend(OCRBackend):
    """DocTR + TrOCR backend (current implementation)"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config, "doctr_trocr")
        self.doctr_predictor = None
        self.trocr_processor = None
        self.trocr_model = None
        self.layout_model = None
        self.model_config = None
        self.config_path = self.config.get("config_path", "config/model_config.yaml")

    def initialize(self):
        """Initialize DocTR + TrOCR models from YAML config"""
        if self.initialized:
            return

        try:
            with open(self.config_path, 'r') as f:
                full_config = yaml.safe_load(f)

            ocr_algorithm_config = full_config.get('ocr_algorithm_config', {})

            provider_config = None
            possible_names = [self.name]

            if self.name == "doctr_trocr":
                possible_names.extend(["doctr_manga", "doctr_trocr_accurate", "doctr_trocr_fast"])

            for name in possible_names:
                if name in ocr_algorithm_config:
                    provider_config = ocr_algorithm_config[name]
                    break

            if not provider_config:
                provider_config = {
                    'models': full_config.get('models', {}),
                    'processing': full_config.get('processing', {})
                }

            self.model_config = provider_config

            import os

            import layoutparser as lp
            import torch
            from doctr.io import DocumentFile
            from doctr.models import (
                db_mobilenet_v3_large,
                db_resnet50,
                detection_predictor,
                linknet_resnet18,
                linknet_resnet34,
                linknet_resnet50,
            )
            from PIL import Image
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel

            MODEL_ARCHITECTURES = {
                'db_resnet50': db_resnet50,
                'db_mobilenet_v3_large': db_mobilenet_v3_large,
                'linknet_resnet18': linknet_resnet18,
                'linknet_resnet34': linknet_resnet34,
                'linknet_resnet50': linknet_resnet50
            }

            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

            detection_config = self.model_config['models']['detection']

            architecture = detection_config['architecture']
            use_pretrained = detection_config.get('use_pretrained', False)

            if architecture not in MODEL_ARCHITECTURES:
                raise ValueError(f"Unsupported architecture: {architecture}")

            if use_pretrained:
                detector = MODEL_ARCHITECTURES[architecture](pretrained=True).to(device)
                self.doctr_predictor = detection_predictor(
                    arch=architecture,
                    pretrained=True,
                ).to(device)
                self.doctr_predictor.model = detector
            else:
                detector = MODEL_ARCHITECTURES[architecture](pretrained=False).to(device)

                custom_weights = detection_config.get('custom_weights_path')
                if custom_weights and os.path.exists(custom_weights):
                    checkpoint = torch.load(custom_weights, map_location=device)
                    if 'model_state_dict' in checkpoint:
                        detector.load_state_dict(checkpoint['model_state_dict'])
                    else:
                        detector.load_state_dict(checkpoint)

                    self.doctr_predictor = detection_predictor(
                        arch=architecture,
                        pretrained=False,
                    ).to(device)
                    self.doctr_predictor.model = detector
                else:
                    detector = MODEL_ARCHITECTURES[architecture](pretrained=True).to(device)
                    self.doctr_predictor = detection_predictor(
                        arch=architecture,
                        pretrained=True,
                    ).to(device)
                    self.doctr_predictor.model = detector

            postprocessor_config = detection_config.get('postprocessor', {})
            detector.postprocessor.bin_thresh = postprocessor_config.get('bin_thresh', 0.3)
            detector.postprocessor.box_thresh = postprocessor_config.get('box_thresh', 0.3)
            detector.postprocessor.unclip_ratio = postprocessor_config.get('unclip_ratio', 0.5)

            recognition_config = self.model_config['models']['recognition']

            self.trocr_processor = TrOCRProcessor.from_pretrained(recognition_config['model_name'])
            self.trocr_model = VisionEncoderDecoderModel.from_pretrained(
                recognition_config['model_name'],
                use_safetensors=False
            ).to(device)

            layout_config = self.model_config.get('models', {}).get('layout')
            if layout_config:
                try:
                    self.layout_model = lp.Detectron2LayoutModel(
                        layout_config['config'],
                        model_path=layout_config.get('weights_path'),
                        extra_config=["MODEL.ROI_HEADS.SCORE_THRESH_TEST", layout_config.get('confidence_threshold', 0.5)],
                        label_map=layout_config.get('label_map', {0: "Text", 1: "Title", 2: "List", 3: "Table", 4: "Figure"}),
                        device=device
                    )
                except Exception as layout_error:
                    self.layout_model = None

            self.initialized = True

        except ImportError as e:
            raise
        except Exception as e:
            raise

    def detect_and_recognize(self, image: np.ndarray, image_name: str = "image", enable_debug: bool = None) -> Tuple[List[Dict], float, Dict[str, float]]:
        """Perform complete OCR pipeline with DocTR + TrOCR"""
        import os
        import time
        import uuid

        import torch
        from doctr.io import DocumentFile
        from PIL import Image

        start_time = time.time()

        detection_start = time.time()
        bboxes = self._detect_bboxes_doctr(image)
        detection_time = time.time() - detection_start

        recognition_start = time.time()
        words = self._recognize_trocr(image, bboxes)
        recognition_time = time.time() - recognition_start

        total_time = time.time() - start_time
        avg_conf = (sum(w["confidence"] for w in words) / len(words)) if words else 0.0

        timing_info = {
            'detection_time': detection_time,
            'recognition_time': recognition_time,
            'total_time': total_time
        }

        debug_paths = self._save_debug_visualization(image, words, image_name, enable_debug)
        if debug_paths:
            timing_info['debug_paths'] = debug_paths

        return words, avg_conf, timing_info

    def _detect_bboxes_doctr(self, image: np.ndarray) -> List[Dict]:
        """Detect text bounding boxes using DocTR"""
        import os
        import uuid

        from doctr.io import DocumentFile
        from PIL import Image

        pil_image = Image.fromarray(image)
        temp_path = f"/tmp/{uuid.uuid4()}.jpg"
        pil_image.save(temp_path, format="JPEG")

        try:
            doc = DocumentFile.from_images(temp_path)
            det_res = self.doctr_predictor(doc)
            bboxes = []

            for page_pred in det_res:
                words_arr = page_pred.get("words")
                if words_arr is None:
                    continue
                for xmin, ymin, xmax, ymax, conf in words_arr:
                    bboxes.append({
                        "bbox": [xmin, ymin, xmax, ymax],
                        "confidence": float(conf)
                    })
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

        return bboxes

    def _recognize_trocr(self, image: np.ndarray, bboxes: List[Dict]) -> List[Dict]:
        """Recognize text using TrOCR"""
        import torch
        from PIL import Image

        with torch.no_grad():
            recognition_config = self.model_config['models']['recognition']
            batch_size = recognition_config.get('batch_size', 16)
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
