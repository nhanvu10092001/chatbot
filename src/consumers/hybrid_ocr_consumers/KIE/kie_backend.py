"""
Base class for KIE (Key Information Extraction) backends
"""
import re
import time as _time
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

    def _spatial_fallback_extraction(self, ocr_results, start_time):
        extracted_fields = {}

        text_items = []
        for word in ocr_results:
            text = (word.get("text") or "").strip()
            bbox = word.get("bbox")
            conf = word.get("confidence", 0.5)

            if not text:
                continue

            text_items.append(
                {
                    "text": text,
                    "bbox": bbox,
                    "confidence": conf,
                }
            )

        if not text_items:
            total_time = _time.time() - start_time
            return (
                {"error": "No OCR text available for spatial fallback."},
                0.0,
                {"extraction_time": total_time, "total_time": total_time},
            )

        full_text = " ".join(item["text"] for item in text_items)

        patterns = {
            "invoice_number": re.compile(
                r"(?i)(?:invoice|inv|bill|no\.?)\s*[:#]?\s*([A-Z0-9\-\/]+)"
            ),
            
            "total_amount": re.compile(
                r"(?i)(?:grand\s*total|total\s*amount|amount\s*due|total)\s*[:]*\s*"
                r"([¥\$€£₫]?\s*\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?)"
            ),
            
            "date": re.compile(
                r"(\d{4}[/-]\d{1,2}[/-]\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
            ),
            
            "email": re.compile(
                r"([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)"
            ),
            
            "phone": re.compile(
                r"(\+?\d[\d\s\-]{7,}\d)"
            ),
        }

        field_confidences = []
        for field, pattern in patterns.items():
            matches = list(pattern.finditer(full_text))
            if not matches:
                continue

            m = matches[0]

            if m.lastindex and m.lastindex >= 1:
                value = m.group(1).strip()
            else:
                value = m.group(0).strip()

            span_start = max(m.start() - 30, 0)
            span_end = min(m.end() + 30, len(full_text))
            context = full_text[span_start:span_end]

            base_conf = 0.6
            extracted_fields[field] = {
                "value": value,
                "confidence": base_conf,
                "method": "regex_spatial_fallback",
                "pattern": pattern.pattern,
                "context": context,
            }
            field_confidences.append(base_conf)

        avg_confidence = (
            sum(field_confidences) / len(field_confidences)
            if field_confidences
            else 0.0
        )

        total_time = _time.time() - start_time
        timing_info = {"extraction_time": total_time, "total_time": total_time}

        return extracted_fields, avg_confidence, timing_info