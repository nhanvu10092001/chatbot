import base64
import json
import logging
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import numpy as np

from .kie_backend import KIEBackend


class RuleBasedKIEBackend(KIEBackend):
    """Rule-based KIE backend using regex and pattern matching"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config, "rule_based")
        self.extraction_rules = {}
        self.field_patterns = {}

    def initialize(self):
        """Initialize rule-based extraction patterns"""
        if self.initialized:
            return

        try:
            self.extraction_rules = self.config.get('extraction_rules', {})
            self.field_patterns = self.config.get('field_patterns', {})

            default_patterns = {
                'email': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
                'phone': r'(\+?1[-.\s]?)?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}',
                'date': r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{4}[/-]\d{1,2}[/-]\d{1,2}\b',
                'amount': r'\$?\d+[\d,]*\.?\d*',
                'invoice_number': r'(?i)(?:invoice|inv)\s*#?\s*(\w+)',
                'order_number': r'(?i)(?:order|ord)\s*#?\s*(\w+)',
            }

            for field, pattern in default_patterns.items():
                if field not in self.field_patterns:
                    self.field_patterns[field] = pattern

            self.initialized = True

        except Exception as e:
            raise

    def extract_key_information(
        self,
        image: np.ndarray,
        ocr_results: List[Dict],
        image_name: str = "image"
    ) -> Tuple[Dict[str, Any], float, Dict[str, float]]:
        """Extract key information using rule-based patterns"""
        import re

        start_time = time.time()

        full_text = " ".join([word.get("text", "") for word in ocr_results])

        extracted_fields = {}
        total_confidence = 0.0
        field_count = 0

        for field_name, pattern in self.field_patterns.items():
            matches = re.finditer(pattern, full_text, re.IGNORECASE)
            field_matches = []

            for match in matches:
                if match.group():
                    field_matches.append({
                        'value': match.group().strip(),
                        'confidence': 0.8,
                        'position': match.span()
                    })

            if field_matches:
                extracted_fields[field_name] = field_matches[0] if len(field_matches) == 1 else field_matches
                total_confidence += 0.8
                field_count += 1

        for rule_name, rule_config in self.extraction_rules.items():
            if 'pattern' in rule_config:
                pattern = rule_config['pattern']
                matches = re.finditer(pattern, full_text, re.IGNORECASE)

                for match in matches:
                    if match.group():
                        extracted_fields[rule_name] = {
                            'value': match.group().strip(),
                            'confidence': rule_config.get('confidence', 0.8),
                            'position': match.span()
                        }
                        total_confidence += rule_config.get('confidence', 0.8)
                        field_count += 1

        total_time = time.time() - start_time
        avg_confidence = total_confidence / field_count if field_count > 0 else 0.0

        timing_info = {
            'extraction_time': total_time,
            'total_time': total_time
        }

        return extracted_fields, avg_confidence, timing_info
