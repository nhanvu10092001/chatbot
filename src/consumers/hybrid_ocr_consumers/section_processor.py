"""
Section Processor - Wrapper combining Section Division + OCR Processing

Compatible with both legacy SectionBasedProcessor and new SectionFactory.
Provides unified interface for section-based OCR pipeline.

Usage:
    # Using factory (new)
    processor = SectionProcessor(ocr_backend, divider_method='yolo')

    # Using legacy (old)
    processor = SectionProcessor(ocr_backend, divider_method='line')

    # Process sections
    section_data = processor.process_sections(image, image_name)
"""

import logging
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np

from SectionDivision import SectionDivider, SectionFactory

logger = logging.getLogger(__name__)


class SectionProcessor:
    """
    Wrapper that combines Section Division + OCR processing.

    Flow: Image → Section Division → OCR on each section → Format results

    This class bridges the gap between:
    - SectionFactory (returns section boundaries)
    - OCR Backend (processes each section)
    - KIE Backend (needs formatted OCR results per section)
    """

    def __init__(
        self,
        ocr_backend,
        divider_method: str = 'line',
        divider_config: Dict[str, Any] = None
    ):
        """
        Initialize section processor.

        Args:
            ocr_backend: OCR backend instance (from OCRFactory)
            divider_method: Section division method ('line', 'paragraph', 'model', 'yolo')
            divider_config: Configuration dict for the divider (optional)
        """
        self.ocr_backend = ocr_backend
        self.divider_method = divider_method
        self.divider_config = divider_config or {}

        # Create section divider using factory
        try:
            self.divider: SectionDivider = SectionFactory.create_divider(
                method=divider_method,
                config=self.divider_config
            )
            logger.info(f"Initialized SectionProcessor with method='{divider_method}'")
        except ValueError as e:
            logger.warning(f"Failed to create divider: {e}. Falling back to 'line' method.")
            self.divider = SectionFactory.create_divider('line', {})
            self.divider_method = 'line'

    def process_sections(self, image: np.ndarray, image_name: str) -> List[Dict]:
        """
        Process image sections with OCR.

        Compatible with SectionBasedProcessor.process_sections() interface.

        Args:
            image: Full document image (H, W, C)
            image_name: Image identifier for logging

        Returns:
            List of section data dictionaries with format:
            [
                {
                    'section_idx': 0,
                    'section_image': np.ndarray,
                    'ocr_results': [{'text': ..., 'bbox': ..., 'confidence': ...}],
                    'y_range': (y_start, y_end)
                },
                ...
            ]
        """
        # Step 1: Divide sections using factory
        sections = self.divider.divide_sections(image)
        logger.debug(f"Divided {image_name} into {len(sections)} sections using '{self.divider_method}'")

        # Step 2: Process each section with OCR
        section_data_list = []

        for idx, (y_start, y_end) in enumerate(sections):
            # Crop section image
            section_image = image[y_start:y_end, :]

            # Run OCR on section
            try:
                ocr_results, _, _ = self.ocr_backend.detect_and_recognize(
                    section_image, f"{image_name}_section_{idx}"
                )
            except Exception as e:
                logger.warning(f"OCR failed on section {idx} of {image_name}: {e}")
                ocr_results = []

            # Normalize and format OCR results
            section_height, section_width = section_image.shape[:2]
            normalized_results = []

            for word in ocr_results:
                if 'bbox' not in word:
                    continue

                # OCR already returns normalized bbox (0-1), just pass through
                bbox = word['bbox']

                normalized_results.append({
                    'text': word.get('text', ''),
                    'bbox': bbox,  # Already normalized to 0-1
                    'confidence': word.get('confidence', 0.5)
                })

            # Append section data
            section_data_list.append({
                'section_idx': idx,
                'section_image': section_image,
                'ocr_results': normalized_results,
                'y_range': (y_start, y_end)
            })

        return section_data_list

    def visualize_sections(self, image: np.ndarray) -> np.ndarray:
        """
        Visualize detected section boundaries on image.

        Args:
            image: Input document image

        Returns:
            Image with section boundaries drawn
        """
        sections = self.divider.divide_sections(image)
        return self.divider.visualize_sections(image, sections)

    def get_statistics(self, image: np.ndarray) -> Dict[str, Any]:
        """
        Get statistics about detected sections.

        Args:
            image: Input document image

        Returns:
            Statistics dictionary with keys:
            - num_sections
            - min_height, max_height, avg_height
            - total_height
            - method (division method used)
        """
        sections = self.divider.divide_sections(image)
        stats = self.divider.get_statistics(sections)
        stats['method'] = self.divider_method
        return stats


# Backward compatibility alias
class SectionBasedProcessor(SectionProcessor):
    """
    Legacy alias for backward compatibility.

    Old code using SectionBasedProcessor will continue to work.
    """

    def __init__(
        self,
        ocr_backend,
        min_line_length: int = 800,
        max_gap: int = 20,
        divider_method: str = 'line',
        divider_config: Dict[str, Any] = None
    ):
        """
        Initialize with legacy parameters support.

        Args:
            ocr_backend: OCR backend instance
            min_line_length: Legacy param - mapped to divider config
            max_gap: Legacy param - mapped to divider config
            divider_method: Section division method
            divider_config: Override config (if None, use legacy params)
        """
        # Map legacy params to new config format
        if divider_config is None and divider_method == 'line':
            divider_config = {
                'min_line_length': min_line_length,
                'gap_threshold': max_gap
            }

        super().__init__(ocr_backend, divider_method, divider_config)

        # Store legacy params for compatibility
        self.min_line_length = min_line_length
        self.max_gap = max_gap
