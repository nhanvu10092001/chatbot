"""
Model-based section divider using deep learning for paragraph segmentation

Uses LayoutParser with PubLayNet Faster R-CNN model for document layout analysis.
Model source: https://huggingface.co/nlpconnect/PubLayNet-faster_rcnn_R_50_FPN_3x
"""

import os
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np

from .abs_section_divider import SectionDivider


class ModelBasedDivider(SectionDivider):
    """
    Divide document sections using deep learning model for paragraph segmentation

    Method: Use pre-trained document layout analysis model to detect
            text regions, paragraphs, and logical sections

    Best for: Complex documents, mixed content (text + images + tables)

    NOTE: This is a placeholder implementation. Needs actual model integration.
    """

    def _setup(self):
        """Setup model and parameters"""
        self.model_type = self.config.get('model_type', 'layoutparser')
        self.confidence_threshold = self.config.get('confidence_threshold', 0.5)
        self.merge_close_sections = self.config.get('merge_close_sections', True)
        self.min_section_distance = self.config.get('min_section_distance', 30)

        self._load_model()

    def _load_model(self):
        """
        Load PubLayNet Faster R-CNN model via LayoutParser + Detectron2.

        Uses local model files downloaded from HuggingFace:
          https://huggingface.co/nlpconnect/PubLayNet-faster_rcnn_R_50_FPN_3x
        """
        try:
            import layoutparser as lp

            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            default_config = os.path.join(project_root, 'models', 'layoutparser', 'config.yml')
            config_path = self.config.get('config_path', default_config)

            if not os.path.exists(config_path):
                self.model = None
                return

            weights_path = os.path.join(project_root, 'models', 'layoutparser', 'model_final.pth')
            if not os.path.exists(weights_path):
                self.model = None
                return

            label_map = {0: "Text", 1: "Title", 2: "List", 3: "Table", 4: "Figure"}

            self.model = lp.Detectron2LayoutModel(
                config_path,
                extra_config=[
                    "MODEL.ROI_HEADS.SCORE_THRESH_TEST", self.confidence_threshold,
                    "MODEL.WEIGHTS", weights_path,
                ],
                label_map=label_map
            )

        except ImportError as e:
            self.model = None
        except Exception as e:
            self.model = None

    def divide_sections(self, image: np.ndarray) -> List[Tuple[int, int]]:
        """
        Divide sections using model-based paragraph detection

        Args:
            image: Document image (H, W, C)

        Returns:
            List of (y_start, y_end) section boundaries
        """
        if self.model is None:
            return self._fallback_division(image)

        height, width = image.shape[:2]

        detections = self._run_inference(image)

        sections = self._detections_to_sections(detections, height)

        return sections

    def _run_inference(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """
        Run model inference on image

        Args:
            image: Input image

        Returns:
            List of detection dictionaries with keys:
              - bbox: [x1, y1, x2, y2]
              - label: 'paragraph', 'title', 'table', etc.
              - confidence: float
        """
        if self.model is None:
            return []

        try:
            import layoutparser as lp

            if len(image.shape) == 3 and image.shape[2] == 3:
                image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            else:
                image_rgb = image

            layout = self.model.detect(image_rgb)

            detections = []
            for block in layout:
                detection = {
                    'bbox': [block.block.x_1, block.block.y_1, block.block.x_2, block.block.y_2],
                    'label': block.type,
                    'confidence': block.score
                }
                detections.append(detection)

            return detections

        except Exception as e:
            return []

    def _detections_to_sections(self, detections: List[Dict], image_height: int) -> List[Tuple[int, int]]:
        """
        Convert model detections to section boundaries

        Strategy:
        1. Filter detections by confidence
        2. Group text blocks that are close vertically
        3. Create sections based on text block boundaries
        4. Merge sections that are too close

        Args:
            detections: List of detection dictionaries
            image_height: Height of input image

        Returns:
            List of (y_start, y_end) section boundaries
        """
        if not detections:
            return [(0, image_height)]

        text_types = {'Text', 'Title', 'List', 'Table', 'Paragraph'}
        text_detections = [
            d for d in detections
            if d['confidence'] >= self.confidence_threshold and d['label'] in text_types
        ]

        if not text_detections:
            return [(0, image_height)]

        text_detections.sort(key=lambda d: d['bbox'][1])

        sections = []
        for det in text_detections:
            x1, y1, x2, y2 = det['bbox']
            y_start = int(y1)
            y_end = int(y2)

            if y_end - y_start < 30:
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

        return sections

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
