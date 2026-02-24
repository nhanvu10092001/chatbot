"""
YOLO-based section divider using YOLOv10 Document Layout Analysis

Model: https://huggingface.co/omoured/YOLOv10-Document-Layout-Analysis
Paper: DocLayNet dataset for document layout analysis
"""

import os
import sys
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np

try:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import yolo_torch_patch
except ImportError:
    pass

from .abs_section_divider import SectionDivider


class YOLODivider(SectionDivider):
    """
    Divide document sections using YOLOv10 trained on DocLayNet

    Method: Use YOLOv10 object detection model to detect document
            layout elements (text, title, list, table, figure, etc.)

    Best for: Real-time inference, diverse document types, complex layouts

    Model trained on DocLayNet dataset:
    - 69,103 training images
    - Labels: Caption, Footnote, Formula, List-item, Page-footer,
              Page-header, Picture, Section-header, Table, Text, Title
    """

    def _setup(self):
        """Setup YOLO model and parameters"""
        self.model_variant = self.config.get('model_variant', 'yolov10x')
        self.model_path = self.config.get('model_path', None)
        self.confidence_threshold = self.config.get('confidence_threshold', 0.3)
        self.iou_threshold = self.config.get('iou_threshold', 0.45)

        self.text_types = self.config.get('text_types',
            ['Text', 'List-item', 'Section-header', 'Title', 'Table', 'Caption', 'Formula', 'Footnote'])
        self.merge_close_sections = self.config.get('merge_close_sections', True)
        self.min_section_distance = self.config.get('min_section_distance', 30)
        self.min_section_height = self.config.get('min_section_height', 50)

        self._load_model()

    def _load_model(self):
        """
        Load YOLOv10 model

        Installation:
            git clone https://github.com/THU-MIG/yolov10.git
            cd yolov10
            pip install -r requirements.txt
            pip install -e .

        Download weights:
            https://github.com/moured/YOLOv10-Document-Layout-Analysis/releases
        """
        try:
            from ultralytics import YOLOv10

            if self.model_path is None:
                model_dir = "models/yolov10_doclaynet"
                model_file = f"{self.model_variant}_doclaynet.pt"
                self.model_path = os.path.join(model_dir, model_file)

            if not os.path.exists(self.model_path):
                self.model = None
                return

            self.model = YOLOv10(self.model_path)

        except ImportError as e:
            self.model = None
        except Exception as e:
            self.model = None

    def divide_sections(self, image: np.ndarray) -> List[Tuple[int, int]]:
        """
        Divide sections using YOLOv10 document layout detection

        Args:
            image: Document image (H, W, C)

        Returns:
            List of (y_start, y_end) section boundaries
        """
        if self.model is None:
            return self._fallback_division(image)

        height, width = image.shape[:2]

        detections = self._run_inference(image)

        if not detections:
            return [(0, height)]

        sections = self._detections_to_sections(detections, height)

        return sections

    def _run_inference(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """
        Run YOLO inference on image

        Args:
            image: Input image

        Returns:
            List of detection dictionaries with keys:
              - bbox: [x1, y1, x2, y2]
              - label: class name
              - confidence: float
        """
        if self.model is None:
            return []

        try:
            results = self.model.predict(
                source=image,
                conf=self.confidence_threshold,
                iou=self.iou_threshold,
                verbose=False
            )

            detections = []
            for result in results:
                boxes = result.boxes
                for i in range(len(boxes)):
                    bbox = boxes.xyxy[i].cpu().numpy()
                    conf = float(boxes.conf[i].cpu().numpy())
                    cls_id = int(boxes.cls[i].cpu().numpy())
                    label = result.names[cls_id]

                    detection = {
                        'bbox': bbox.tolist(),
                        'label': label,
                        'confidence': conf
                    }
                    detections.append(detection)

            return detections

        except Exception as e:
            return []

    def _detections_to_sections(self, detections: List[Dict], image_height: int) -> List[Tuple[int, int]]:
        """
        Convert YOLO detections to section boundaries

        Strategy:
        1. Filter for text-like elements only
        2. Sort by Y position
        3. Group consecutive text blocks into sections
        4. Merge sections that are too close

        Args:
            detections: List of detection dictionaries
            image_height: Height of input image

        Returns:
            List of (y_start, y_end) section boundaries
        """
        text_detections = [
            d for d in detections
            if d['label'] in self.text_types
        ]

        if not text_detections:
            text_detections = detections

        if not text_detections:
            return [(0, image_height)]

        text_detections.sort(key=lambda d: d['bbox'][1])

        sections = []
        for det in text_detections:
            x1, y1, x2, y2 = det['bbox']
            y_start = int(y1)
            y_end = int(y2)

            if y_end - y_start < self.min_section_height:
                continue

            if self.merge_close_sections and sections:
                prev_start, prev_end = sections[-1]
                if y_start - prev_end < self.min_section_distance:
                    sections[-1] = (prev_start, max(prev_end, y_end))
                    continue

            sections.append((y_start, y_end))

        if not sections:
            return [(0, image_height)]

        sections[0] = (0, sections[0][1])
        sections[-1] = (sections[-1][0], image_height)

        filled_sections = []
        for i in range(len(sections)):
            if i == 0:
                filled_sections.append(sections[i])
            else:
                prev_end = filled_sections[-1][1]
                curr_start, curr_end = sections[i]

                if curr_start > prev_end:
                    filled_sections[-1] = (filled_sections[-1][0], curr_start)

                filled_sections.append((curr_start, curr_end))

        return filled_sections

    def _fallback_division(self, image: np.ndarray) -> List[Tuple[int, int]]:
        """
        Fallback to simple division when model is not available

        Args:
            image: Input image

        Returns:
            Single section covering entire image
        """
        height = image.shape[0]
        return [(0, height)]
