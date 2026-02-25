"""
Line-based section divider using horizontal line detection (Otsu + morphology).

Algorithm mirrors section_based_ocr_backend.py used in eval pipeline
(the one that achieved F1=0.709 / F1=0.698 in evaluation).
"""

from typing import Any, Dict, List, Tuple

import cv2
import numpy as np

from .abs_section_divider import SectionDivider


class LineBasedDivider(SectionDivider):
    """
    Divide document sections based on horizontal line detection.

    Method: Otsu binarisation → morphological horizontal-line isolation
            → Hough line transform → section boundaries.

    Best for: Forms with clear printed horizontal separator lines.
    """

    def _setup(self):
        self.min_line_length  = self.config.get("min_line_length",  800)
        self.max_gap          = self.config.get("max_gap",           20)
        self.min_section_height = self.config.get("min_section_height", 20)
        self.margin           = self.config.get("margin",            10)

    def divide_sections(self, image: np.ndarray) -> List[Tuple[int, int]]:
        gray   = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image.copy()
        height = gray.shape[0]

        y_lines = self._detect_horizontal_lines(gray)
        return self._create_sections(height, y_lines)

    # ── private ───────────────────────────────────────────────────────────────

    def _detect_horizontal_lines(self, gray: np.ndarray) -> List[int]:
        # Otsu threshold → isolate dark ink on white paper
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

        # Morphological open with horizontal kernel → keep only long horizontal strokes
        h_kernel   = cv2.getStructuringElement(cv2.MORPH_RECT, (self.min_line_length // 10, 1))
        h_lines_img = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel, iterations=2)

        lines = cv2.HoughLinesP(
            h_lines_img,
            rho=1,
            theta=np.pi / 180,
            threshold=100,
            minLineLength=self.min_line_length,
            maxLineGap=self.max_gap,
        )
        if lines is None:
            return []

        y_coords = []
        for line in lines:
            x1, y1, x2, y2 = line[0]
            if abs(y2 - y1) < 5:          # nearly horizontal only
                y_coords.append((y1 + y2) // 2)

        if not y_coords:
            return []

        y_coords = sorted(set(y_coords))
        merged = [y_coords[0]]
        for y in y_coords[1:]:
            if y - merged[-1] > 20:        # merge lines within 20px
                merged.append(y)

        return merged

    def _create_sections(self, height: int, y_lines: List[int]) -> List[Tuple[int, int]]:
        if not y_lines:
            return [(0, height)]

        boundaries = [0] + y_lines + [height]
        sections   = []

        for i in range(len(boundaries) - 1):
            y_start = boundaries[i]
            y_end   = boundaries[i + 1]

            # trim margin around detected lines (skip first and last boundary)
            if i > 0:
                y_start = min(y_start + self.margin, y_end)
            if i < len(boundaries) - 2:
                y_end = max(y_end - self.margin, y_start)

            if y_end - y_start > self.min_section_height:
                sections.append((y_start, y_end))

        return sections if sections else [(0, height)]
