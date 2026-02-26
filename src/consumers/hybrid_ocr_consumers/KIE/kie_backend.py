"""
Base class for KIE (Key Information Extraction) backends
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import numpy as np


class KIEBackend(ABC):
    """Abstract base class for KIE backends"""

    def __init__(self, config: Dict[str, Any], name: str = "base"):
        self.config = config
        self.name = name
        self.initialized = False

    @abstractmethod
    def initialize(self) -> None:
        """Initialize the KIE backend"""
        raise NotImplementedError("Subclass must implement initialize()")

    def extract_with_schema(
        self,
        image: np.ndarray,
        prompt: str,
        schema: Dict[str, Any],
        schema_name: str = "extraction_schema",
        strict: bool = False,
        enable_debug: bool = None
    ) -> Dict[str, Any]:
        """
        Extract key-value pairs from image using schema (VLM-based backends).

        Returns:
            Dict containing result, usage, cost, and processing_time
        """
        raise NotImplementedError("Subclass must implement extract_with_schema()")

    def normalize_output_result(
        self,
        extraction_result: Dict[str, Any],
        field_mapping: Dict[tuple, str]
    ) -> Dict[str, Any]:
        raise NotImplementedError("Subclass must implement normalize_output_result()")

    def save_debug_and_visualization(
        self,
        result: Dict[str, Any],
        debug_folder_path: str,
        image_name: str
    ) -> None:
        raise NotImplementedError("Subclass must implement save_debug_and_visualization()")
