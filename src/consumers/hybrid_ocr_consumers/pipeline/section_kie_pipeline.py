"""
Section-based OCR + KIE Pipeline

Mirrors the logic in run_comprehensive_comparison.py / eval_pipeline.py:
  1. Detect horizontal sections by finding dark divider lines
  2. For each section: crop → OCR → prepend section context → KIE (LayoutXLM/LiLT/Ensemble)
  3. Adjust entity bboxes back to full-image coordinates
  4. Merge entities across sections

Uses LayoutXLM / LiLT / Ensemble directly (no VLM) — bboxes come from model output,
so the ExhaustiveMapper step is skipped.

Output format is compatible with consumers._normalize_output:
    {
        "ocr":  {"words": [...], "confidence": float, "timing": {}},
        "kie":  {"result": {entity_type: {"value", "bbox", "confidence"}}},
        "bbox_mapping": {entity_type: {"value": str, "bbox": [x1,y1,x2,y2]}},
        "timing": {}
    }
"""

import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from OCR import OCRFactory
from SectionDivision import SectionFactory

from .base_pipeline import BasePipeline

logger = logging.getLogger(__name__)

# Must match SECTION_NUMBER_TEMPLATES in KIE/layoutlm_dataset_v2.py (training data).
# Key = 0-based section index; value = [S0x] token prepended to first word's text.
SECTION_NUMBER_TEMPLATES: Dict[Any, str] = {
    0: '[S01]', 1: '[S02]', 2: '[S03]', 3: '[S04]', 4: '[S05]',
    5: '[S06]', 6: '[S07]', 7: '[S08]', 8: '[S09]', 9: '[S10]',
    10: '[S11]', 11: '[S12]', 'default': '[S00]',
}

# Patterns to extract section number from OCR header text
# e.g. "【3.設計者】" → 3
_SECTION_NUMBER_PATTERNS = [
    r'【(\d+)[\.．]',          # 【3.設計者】
    r'\[(\d+)[\.．]',          # [3.xxx]
    r'「(\d+)[\.．]',          # 「3.xxx」
    r'^(\d+)[\.．]\s*\S',      # 3. xxx at start
]


def detect_actual_section_number(ocr_words: List[Dict]) -> Optional[int]:
    """
    Read section number from the first OCR words of a section.
    Returns an int (1-20) if found, otherwise None.
    """
    for word_info in ocr_words[:10]:
        text = word_info.get("text", "")
        for pattern in _SECTION_NUMBER_PATTERNS:
            match = re.search(pattern, text)
            if match:
                try:
                    num = int(match.group(1))
                    if 1 <= num <= 20:
                        return num
                except (ValueError, IndexError):
                    continue
    return None



def adjust_entity_y(entity: Dict[str, Any], y_offset: int) -> Dict[str, Any]:
    """Add y_offset to bbox y-coordinates to convert section-relative → full-image."""
    e = dict(entity)
    bbox = e.get("bbox", [])
    if bbox and len(bbox) == 4:
        e["bbox"] = [bbox[0], bbox[1] + y_offset, bbox[2], bbox[3] + y_offset]
    return e


class SectionKIEPipeline(BasePipeline):
    """
    Section-aware OCR+KIE pipeline for Japanese construction permit forms.

    KIE backend options (set via kie_config["backend"]):
        - "layoutxlm"  → LayoutLMKIEBackend
        - "lilt"       → LiLTKIEBackend
        - "ensemble"   → EnsembleKIEBackend

    Config structure:
    {
        "ocr": { ... paddleocr/easyocr config ... },
        "kie": {
            "backend": "layoutxlm",   # or "lilt" / "ensemble"
            "layoutxlm": {
                "model_name": "/path/to/model",
                "label_mapping_path": "/path/to/label_mapping.json"
            },
            "lilt": {
                "model": {"base_model": "...", "tokenizer_model": "..."},
                "dataset": {"label_mapping_path": "..."}
            },
            "ensemble": {
                "models": [...],
                "strategy": "confidence_voting",
                ...
            },
            "use_section_context": true,
            "section_context_type": "number"   # "number" → "section 1:"
        },
        "section": {
            "dark_threshold": 80,
            "line_fraction": 0.30,
            "min_section_height": 20
        },
        "ocr_backend": "paddleocr",
        "debug": {}
    }
    """

    def __init__(
        self,
        ocr_config: Dict[str, Any] = None,
        kie_config: Dict[str, Any] = None,
        section_config: Dict[str, Any] = None,
        ocr_backend_name: str = "paddleocr",
        debug_config: Dict[str, Any] = None,
    ):
        super().__init__(
            name="SectionKIEPipeline",
            debug=bool(debug_config and debug_config.get("enabled", False)),
        )
        self.ocr_config = ocr_config or {}
        self.kie_config = kie_config or {}
        self.section_config = section_config or {}
        self.ocr_backend_name = ocr_backend_name
        self.debug_config = debug_config or {}

        self.ocr_backend = None
        self.kie_backend = None

    def _init_backends(self):
        if self.ocr_backend is None:
            self.ocr_backend = OCRFactory.create_backend(
                self.ocr_backend_name, config=self.ocr_config
            )

        if self.kie_backend is None:
            backend_type = self.kie_config.get("backend", "layoutxlm").lower()

            if backend_type == "ensemble":
                from KIE.ensemble_backend import EnsembleKIEBackend
                cfg = self.kie_config.get("ensemble", {})
                self.kie_backend = EnsembleKIEBackend(cfg)

            elif backend_type == "lilt":
                from KIE.lilt_backend import LiLTKIEBackend
                cfg = self.kie_config.get("lilt", {})
                self.kie_backend = LiLTKIEBackend(cfg)

            else:
                from KIE.layoutxlm_backend import LayoutLMKIEBackend
                cfg = self.kie_config.get("layoutxlm", {})
                self.kie_backend = LayoutLMKIEBackend(cfg)

            self.kie_backend.initialize()

    def run(
        self,
        image: np.ndarray,
        image_name: str = "image",
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Run the section-based pipeline.

        Args:
            image: Full document image (numpy array, BGR)
            image_name: Identifier for logging / debug

        Returns:
            Dict with keys: ocr, kie, bbox_mapping, timing
        """
        self._init_backends()
        self.context = {"image": image, "image_name": image_name, **kwargs}
        self.timing = {}
        total_start = time.time()

        t0 = time.time()
        section_method = self.section_config.get("method", "line")
        # Per-method config lives under its own key; fall back to flat config for compat
        section_cfg = self.section_config.get(section_method, {}) or {
            k: v for k, v in self.section_config.items()
            if k not in ("method", "line", "paragraph", "model", "yolo")
        }
        divider  = SectionFactory.create_divider(section_method, section_cfg)
        sections = divider.divide_sections(image)
        self.timing["section_detection"] = time.time() - t0
        logger.info(f"[{self.name}] {len(sections)} sections detected (method={section_method})")

        # Step 2+3: per-section OCR → KIE (mirrors eval pipeline — no redundant full-image OCR)
        t0 = time.time()
        all_entities: Dict[str, Any] = {}
        all_ocr_words: List[Dict] = []
        ocr_confidences: List[float] = []
        img_height = image.shape[0]

        use_section_ctx = self.kie_config.get("use_section_context", False)
        detect_actual = self.kie_config.get("detect_actual_section", False)

        for sec_idx, (y_start, y_end) in enumerate(sections, start=1):
            section_img = image[y_start:y_end, :]

            sec_words, sec_conf, _ = self.ocr_backend.detect_and_recognize(
                section_img,
                image_name=f"{image_name}_sec{sec_idx}",
                enable_debug=False,
            )
            ocr_confidences.append(sec_conf)

            # Collect words with bbox adjusted to full-image coordinates
            section_height = y_end - y_start
            for w in sec_words:
                bbox = w.get("bbox", [])
                if len(bbox) == 4:
                    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
                    all_ocr_words.append({**w, "bbox": [
                        x1,
                        (y1 * section_height + y_start) / img_height,
                        x2,
                        (y2 * section_height + y_start) / img_height,
                    ]})
                else:
                    all_ocr_words.append(w)

            if use_section_ctx and sec_words:
                # Determine 0-based template key (matches training: layoutlm_dataset_v2.py)
                if detect_actual:
                    actual_num = detect_actual_section_number(sec_words)
                    # actual_num is 1-based → 0-based key (e.g. section 3 → key 2 → [S03])
                    template_key = (actual_num - 1) if actual_num is not None else (sec_idx - 1)
                else:
                    # sequential: sec_idx starts at 1 → key 0-based
                    template_key = sec_idx - 1

                section_prefix = SECTION_NUMBER_TEMPLATES.get(
                    template_key, SECTION_NUMBER_TEMPLATES['default']
                )

                # Prepend [S0x] to first word's text (same as training dataset)
                sec_words = list(sec_words)
                first = dict(sec_words[0])
                first["text"] = f"{section_prefix} {first['text']}"
                sec_words[0] = first

            if not sec_words:
                logger.debug(f"[{self.name}] Section {sec_idx}: no OCR words, skipping")
                continue

            try:
                result, conf, _ = self.kie_backend.extract_key_information(
                    image=section_img,
                    ocr_results=sec_words,
                    image_name=f"{image_name}_sec{sec_idx}",
                )
                logger.debug(
                    f"[{self.name}] Section {sec_idx} y=[{y_start},{y_end}]: "
                    f"{len([k for k in result if k not in ('method','processed_words','num_entities','error')])} entities "
                    f"conf={conf:.3f}"
                )
            except Exception as e:
                logger.warning(f"[{self.name}] KIE failed for section {sec_idx}: {e}")
                continue

            SKIP_KEYS = {"method", "processed_words", "num_entities", "error", "word_predictions"}
            for label, data in result.items():
                if label in SKIP_KEYS:
                    continue

                if isinstance(data, list):
                    if not data:
                        continue
                    best = max(data, key=lambda x: x.get("confidence", 0.0))
                elif isinstance(data, dict):
                    best = data
                else:
                    continue

                entity = adjust_entity_y(best, y_start)

                existing = all_entities.get(label)
                if existing is None or entity.get("confidence", 0) > existing.get("confidence", 0):
                    all_entities[label] = entity

        self.timing["ocr_and_kie_sections"] = time.time() - t0

        bbox_mapping = {
            label: {"value": e.get("value", ""), "bbox": e.get("bbox", [])}
            for label, e in all_entities.items()
        }

        ocr_conf = float(np.mean(ocr_confidences)) if ocr_confidences else 0.0
        self.timing["total"] = time.time() - total_start
        logger.info(
            f"[{self.name}] Done: {len(bbox_mapping)} fields extracted in {self.timing['total']:.2f}s"
        )

        return self._build_output(all_ocr_words, ocr_conf, all_entities, bbox_mapping)

    def _build_output(
        self,
        ocr_words: List[Dict],
        ocr_conf: float,
        kie_entities: Dict[str, Any],
        bbox_mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "ocr": {
                "words": ocr_words,
                "confidence": ocr_conf,
            },
            "kie": {
                "result": kie_entities,
            },
            "bbox_mapping": bbox_mapping,
            "timing": self.timing,
        }

    def _build_output_from_context(self) -> Dict[str, Any]:  # type: ignore[override]
        return self.context
