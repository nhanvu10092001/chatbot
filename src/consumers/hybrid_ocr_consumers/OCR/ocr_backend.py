"""
Base class for OCR backends
Based on test/ocr_factory.py pattern
"""
import time
import numpy as np
from typing import Any, Dict, List, Tuple
from PIL import Image


class OCRBackend:
    """Base class for OCR backends"""

    def __init__(self, config: Dict[str, Any], name: str = "base"):
        self.config = config
        self.name = name
        self.initialized = False

    def initialize(self):
        """Initialize the OCR backend"""
        raise NotImplementedError

    def detect_and_recognize(
        self,
        image: np.ndarray,
        image_name: str = "image",
        enable_debug: bool = None
    ) -> Tuple[List[Dict], float, Dict[str, float]]:
        """
        Detect and recognize text in image
        Args:
            image: Input image
            image_name: Name for debug output files
            enable_debug: Override debug settings
        Returns: (words_list, confidence, timing_info)
        """
        raise NotImplementedError

    def save_debug_visualization(
        self,
        debug_folder_path: str,
        ocr_results: List,
        image_name: str = "image"
    ) -> None:
        """
        Save debug visualization
        Args:
            debug_folder_path: Path to debug folder
            ocr_results: OCR results to visualize
            image_name: Name of the image
        """
        raise NotImplementedError

    def _save_debug_visualization(
        self,
        image: np.ndarray,
        words: List[Dict],
        image_name: str,
        enable_debug: bool = None,
    ) -> Dict[str, Any]:
        """Save debug visualization if enabled. No-op in base — debug infra not available."""
        return {}
