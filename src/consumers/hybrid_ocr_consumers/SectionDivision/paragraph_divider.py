"""
Paragraph-based section divider - hybrid approach

Strategy:
  1. Try horizontal line detection with relaxed thresholds (shorter/thinner lines)
     to catch more separators than the strict LineBasedDivider
  2. If no lines found, fall back to whitespace gap analysis

This makes it complementary to LineBasedDivider:
  - line:      min_line_length=800  (full-width thick separators only)
  - paragraph: min_line_length=400  (shorter/thinner separators too)
"""

from typing import Any, Dict, List, Tuple

import cv2
import numpy as np

from .abs_section_divider import SectionDivider


class ParagraphDivider(SectionDivider):
    """
    Hybrid section divider: relaxed line detection + whitespace fallback.

    Best for: Documents with varied separator line lengths/thicknesses,
              or text-heavy documents without explicit lines.
    """

    def _setup(self):
        self.min_line_length = self.config.get('min_line_length', 600)
        self.line_gap_threshold = self.config.get('line_gap_threshold', 30)
        self.merge_distance = self.config.get('merge_distance', 20)
        self.canny_low = self.config.get('canny_low', 30)
        self.canny_high = self.config.get('canny_high', 100)
        self.hough_threshold = self.config.get('hough_threshold', 60)
        self.hough_max_gap = self.config.get('hough_max_gap', 80)

        self.min_section_height = self.config.get('min_section_height', 100)

        self.min_gap_height = self.config.get('min_gap_height', 30)
        self.projection_smoothing = self.config.get('projection_smoothing', 3)

    def divide_sections(self, image: np.ndarray) -> List[Tuple[int, int]]:
        height, width = image.shape[:2]

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image

        lines = self._detect_horizontal_lines(gray, width)
        if lines:
            sections = self._sections_from_lines(height, lines)
            sections = self._merge_small_sections(sections)
            return sections

        return self._whitespace_sections(gray, height)

    def _detect_horizontal_lines(self, gray: np.ndarray, width: int) -> List[int]:
        """
        Detect horizontal lines using morphological approach.
        Only finds truly continuous printed lines - not fooled by text edges.
        """
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

        kernel_len = self.min_line_length
        h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_len, 1))
        h_lines = cv2.erode(binary, h_kernel, iterations=1)
        h_lines = cv2.dilate(h_lines, h_kernel, iterations=1)

        row_sums = np.sum(h_lines, axis=1)
        threshold = width * 255 * 0.3
        line_rows = np.where(row_sums > threshold)[0]

        if len(line_rows) == 0:
            return []

        y_coords = []
        group_start = line_rows[0]
        prev = line_rows[0]
        for y in line_rows[1:]:
            if y - prev > self.merge_distance:
                y_coords.append((group_start + prev) // 2)
                group_start = y
            prev = y
        y_coords.append((group_start + prev) // 2)

        filtered = [y_coords[0]]
        for y in y_coords[1:]:
            if y - filtered[-1] >= self.line_gap_threshold:
                filtered.append(y)

        return filtered

    def _sections_from_lines(self, height: int, lines: List[int]) -> List[Tuple[int, int]]:
        """Return ALL sections between consecutive lines (no size filter here)."""
        boundaries = [0] + lines + [height]
        return [(boundaries[i], boundaries[i + 1])
                for i in range(len(boundaries) - 1)
                if boundaries[i + 1] > boundaries[i]]

    def _merge_small_sections(self, sections: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """Merge sections smaller than min_section_height into the previous neighbor."""
        if not sections:
            return sections
        result = [sections[0]]
        for y1, y2 in sections[1:]:
            prev_y1, prev_y2 = result[-1]
            if y2 - y1 < self.min_section_height:
                result[-1] = (prev_y1, y2)
            elif prev_y2 - prev_y1 < self.min_section_height:
                result[-1] = (prev_y1, y2)
            else:
                result.append((y1, y2))
        return result

    def _whitespace_sections(self, gray: np.ndarray, height: int) -> List[Tuple[int, int]]:
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        projection = np.sum(binary, axis=1).astype(float)

        if self.projection_smoothing > 0:
            k = np.ones(self.projection_smoothing) / self.projection_smoothing
            projection = np.convolve(projection, k, mode='same')

        threshold = np.percentile(projection, 10)
        is_white = projection < threshold

        gaps = []
        in_gap, gap_start = False, 0
        for y, white in enumerate(is_white):
            if white and not in_gap:
                gap_start, in_gap = y, True
            elif not white and in_gap:
                if y - gap_start >= self.min_gap_height:
                    gaps.append((gap_start, y))
                in_gap = False
        if in_gap and height - gap_start >= self.min_gap_height:
            gaps.append((gap_start, height))

        if not gaps:
            return [(0, height)]

        sections, current_y = [], 0
        for g_start, g_end in gaps:
            if g_start - current_y >= self.min_section_height:
                sections.append((current_y, g_start))
            current_y = g_end
        if height - current_y >= self.min_section_height:
            sections.append((current_y, height))

        return sections if sections else [(0, height)]
