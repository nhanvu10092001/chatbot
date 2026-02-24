"""
Abstract base class for Section Division methods
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Tuple

import numpy as np


class SectionDivider(ABC):
    """
    Abstract base class for document section division

    Flow: Image → Detect sections → Return section boundaries
    Used at the beginning of pipeline: Section → OCR → KIE
    """

    def __init__(self, config: Dict[str, Any] = None):
        """
        Initialize section divider

        Args:
            config: Configuration dictionary specific to each method
        """
        self.config = config or {}
        self._setup()

    @abstractmethod
    def _setup(self):
        """Setup method-specific configurations"""
        pass

    @abstractmethod
    def divide_sections(self, image: np.ndarray) -> List[Tuple[int, int]]:
        """
        Divide document image into sections

        Args:
            image: Input image (H, W, C) as numpy array

        Returns:
            List of (y_start, y_end) tuples defining section boundaries
            Sections should cover the entire document vertically

        Example:
            [(0, 300), (300, 600), (600, 1000)]
            → 3 sections: [0-300px], [300-600px], [600-1000px]
        """
        pass

    def get_section_image(self, image: np.ndarray, y_start: int, y_end: int) -> np.ndarray:
        """
        Crop image to get section

        Args:
            image: Full document image
            y_start: Section start Y coordinate
            y_end: Section end Y coordinate

        Returns:
            Cropped section image
        """
        return image[y_start:y_end, :, :]

    def visualize_sections(self, image: np.ndarray, sections: List[Tuple[int, int]]) -> np.ndarray:
        """
        Draw section boundaries on image for visualization

        Args:
            image: Input image
            sections: List of (y_start, y_end) tuples

        Returns:
            Image with section boundaries drawn
        """
        import cv2
        vis_image = image.copy()

        for idx, (y_start, y_end) in enumerate(sections):
            cv2.line(vis_image, (0, y_start), (image.shape[1], y_start), (0, 255, 0), 3)
            cv2.line(vis_image, (0, y_end), (image.shape[1], y_end), (0, 255, 0), 3)

            y_center = (y_start + y_end) // 2
            cv2.putText(vis_image, f"Section {idx+1}", (20, y_center),
                       cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 0, 0), 3)

        return vis_image

    def get_statistics(self, sections: List[Tuple[int, int]]) -> Dict[str, Any]:
        """
        Get statistics about detected sections

        Args:
            sections: List of section boundaries

        Returns:
            Statistics dictionary
        """
        heights = [y_end - y_start for y_start, y_end in sections]

        return {
            'num_sections': len(sections),
            'min_height': min(heights) if heights else 0,
            'max_height': max(heights) if heights else 0,
            'avg_height': sum(heights) / len(heights) if heights else 0,
            'total_height': sections[-1][1] - sections[0][0] if sections else 0
        }
