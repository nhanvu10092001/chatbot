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

    @abstractmethod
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
        Extract key-value pairs from image using schema

        Args:
            image: Input image as numpy array
            prompt: Extraction prompt
            schema: JSON schema for structured output
            schema_name: Name of the schema
            strict: Whether to enforce strict schema validation

        Returns:
            Dict containing result, usage, cost, and processing_time
        """
        raise NotImplementedError("Subclass must implement extract_with_schema()")

    @abstractmethod
    def normalize_output_result(
        self,
        extraction_result: Dict[str, Any],
        field_mapping: Dict[tuple, str]
    ) -> Dict[str, Any]:
        """
        Normalize extraction result to standard format

        Args:
            extraction_result: Raw extraction result
            field_mapping: Mapping from (section, field) to output key

        Returns:
            Normalized key-value dict
        """
        raise NotImplementedError("Subclass must implement normalize_output_result()")

    @abstractmethod
    def save_debug_and_visualization(
        self,
        result: Dict[str, Any],
        debug_folder_path: str,
        image_name: str
    ) -> None:
        """
        Save debug output and visualization

        Args:
            result: Extraction result to save
            debug_folder_path: Path to debug folder
            image_name: Name of the image for file naming
        """
        raise NotImplementedError("Subclass must implement save_debug_and_visualization()")
