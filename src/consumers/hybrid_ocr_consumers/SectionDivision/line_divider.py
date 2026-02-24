"""
Line-based section divider using horizontal line detection
"""

from typing import Any, Dict, List, Tuple

import cv2
import numpy as np

from .abs_section_divider import SectionDivider


class LineBasedDivider(SectionDivider):
    """
    Divide document sections based on horizontal line detection

    Method: Detect strong horizontal lines (borders, separators) and use them
            as section boundaries

    Best for: Forms with clear horizontal separators, tables
    """

    def _setup(self):
        """Setup line detection parameters"""
        self.min_line_length = self.config.get('min_line_length', 800)
        self.line_thickness_threshold = self.config.get('line_thickness_threshold', 5)
        self.gap_threshold = self.config.get('gap_threshold', 100)

        self.canny_low = self.config.get('canny_low', 50)
        self.canny_high = self.config.get('canny_high', 150)

        self.hough_threshold = self.config.get('hough_threshold', 100)
        self.min_line_gap = self.config.get('min_line_gap', 50)

    def divide_sections(self, image: np.ndarray) -> List[Tuple[int, int]]:
        """
        Divide sections using horizontal line detection

        Args:
            image: Document image (H, W, C)

        Returns:
            List of (y_start, y_end) section boundaries
        """
        height, width = image.shape[:2]

        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image

        lines = self._detect_horizontal_lines(gray)

        if not lines:
            return [(0, height)]

        sections = self._create_sections_from_lines(height, lines)

        return sections

    def _detect_horizontal_lines(self, gray_image: np.ndarray) -> List[int]:
        """
        Detect horizontal lines in image

        Args:
            gray_image: Grayscale image

        Returns:
            List of Y coordinates of detected lines (sorted)
        """
        height, width = gray_image.shape

        edges = cv2.Canny(gray_image, self.canny_low, self.canny_high)

        lines_raw = cv2.HoughLinesP(
            edges,
            rho=1,
            theta=np.pi/180,
            threshold=self.hough_threshold,
            minLineLength=self.min_line_length,
            maxLineGap=self.min_line_gap
        )

        if lines_raw is None:
            return []

        horizontal_lines = []

        for line in lines_raw:
            x1, y1, x2, y2 = line[0]

            if abs(y2 - y1) < self.line_thickness_threshold and abs(x2 - x1) > self.min_line_length:
                y_avg = (y1 + y2) // 2
                horizontal_lines.append(y_avg)

        if not horizontal_lines:
            return []

        horizontal_lines = sorted(set(horizontal_lines))

        merged_lines = [horizontal_lines[0]]
        for y in horizontal_lines[1:]:
            if y - merged_lines[-1] > self.gap_threshold:
                merged_lines.append(y)

        return merged_lines

    def _create_sections_from_lines(self, image_height: int, lines: List[int]) -> List[Tuple[int, int]]:
        """
        Create section boundaries from detected lines

        Args:
            image_height: Height of document image
            lines: List of Y coordinates of horizontal lines (sorted)

        Returns:
            List of (y_start, y_end) tuples
        """
        if not lines:
            return [(0, image_height)]

        sections = []

        sections.append((0, lines[0]))

        for i in range(len(lines) - 1):
            sections.append((lines[i], lines[i + 1]))

        sections.append((lines[-1], image_height))

        return sections
