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

import cv2
import numpy as np
from OCR import OCRFactory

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


def detect_section_boundaries(
    image: np.ndarray,
    min_line_length: int = 800,
    max_gap: int = 20,
    min_section_height: int = 20,
    margin: int = 10,
) -> List[Tuple[int, int]]:
    """
    Detect horizontal section boundaries using Hough line transform.

    Mirrors section_based_ocr_backend.py used in evaluation (F1=0.712).

    Args:
        image: BGR numpy array
        min_line_length: minimum pixel length of a horizontal divider line
        max_gap: maximum gap allowed within a line
        min_section_height: sections shorter than this (px) are discarded
        margin: pixels to trim from each side of a detected line

    Returns:
        List of (y_start, y_end) tuples — one per section
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image.copy()
    height = gray.shape[0]

    # Otsu threshold + morphological ops to isolate horizontal lines
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (min_line_length // 10, 1))
    h_lines_img = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel, iterations=2)

    lines = cv2.HoughLinesP(
        h_lines_img,
        rho=1,
        theta=np.pi / 180,
        threshold=100,
        minLineLength=min_line_length,
        maxLineGap=max_gap,
    )

    if lines is None:
        return [(0, height)]

    # Collect y-coords of nearly-horizontal lines
    y_coords = []
    for line in lines:
        x1, y1, x2, y2 = line[0]
        if abs(y2 - y1) < 5:
            y_coords.append((y1 + y2) // 2)

    if not y_coords:
        return [(0, height)]

    # Merge nearby lines (min 20px apart)
    y_coords = sorted(set(y_coords))
    merged = [y_coords[0]]
    for y in y_coords[1:]:
        if y - merged[-1] > 20:
            merged.append(y)

    # Build sections between dividers
    boundaries = [0] + merged + [height]
    sections: List[Tuple[int, int]] = []
    for i in range(len(boundaries) - 1):
        y_start = boundaries[i] + margin
        y_end = boundaries[i + 1] - margin
        y_start = max(0, y_start)
        y_end = min(height, y_end)
        if y_end - y_start >= min_section_height:
            sections.append((y_start, y_end))

    return sections if sections else [(0, height)]


def detect_section_boundaries_paragraph(
    image: np.ndarray,
    min_line_length: int = 600,
    min_section_height: int = 100,
    merge_distance: int = 20,
    line_gap_threshold: int = 30,
    min_gap_height: int = 30,
    **kwargs,
) -> List[Tuple[int, int]]:
    """
    Paragraph-based section boundary detection.

    Strategy (mirrors ParagraphDivider):
      1. Morphological horizontal line extraction with relaxed min_line_length
         (catches shorter/thinner separators than the strict Hough approach)
      2. Whitespace-gap fallback when no lines are found

    Args:
        image: BGR numpy array
        min_line_length: minimum continuous horizontal ink run (px) to count as a line
        min_section_height: sections shorter than this (px) are merged with neighbours
        merge_distance: max gap between rows to treat as the same line
        line_gap_threshold: minimum distance between two detected lines
        min_gap_height: minimum whitespace gap height for fallback mode

    Returns:
        List of (y_start, y_end) tuples — one per section
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image.copy()
    height, width = gray.shape[:2]

    # ── Step 1: morphological line detection ──────────────────────────
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (min_line_length, 1))
    h_lines = cv2.erode(binary, h_kernel, iterations=1)
    h_lines = cv2.dilate(h_lines, h_kernel, iterations=1)

    row_sums = np.sum(h_lines, axis=1)
    line_rows = np.where(row_sums > width * 255 * 0.3)[0]

    if len(line_rows) > 0:
        # Merge consecutive rows into single y coordinate
        y_coords: List[int] = []
        group_start = int(line_rows[0])
        prev = int(line_rows[0])
        for y in line_rows[1:]:
            y = int(y)
            if y - prev > merge_distance:
                y_coords.append((group_start + prev) // 2)
                group_start = y
            prev = y
        y_coords.append((group_start + prev) // 2)

        # Keep lines spaced at least line_gap_threshold apart
        filtered = [y_coords[0]]
        for y in y_coords[1:]:
            if y - filtered[-1] >= line_gap_threshold:
                filtered.append(y)

        sections = _sections_from_boundaries(height, filtered)
        sections = _merge_small_sections(sections, min_section_height)
        logger.debug(f"[paragraph] line mode: {len(filtered)} separators → {len(sections)} sections")
        return sections

    # ── Step 2: whitespace fallback ──────────────────────────────────
    _, binary2 = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    projection = np.sum(binary2, axis=1).astype(float)
    k = np.ones(3) / 3
    projection = np.convolve(projection, k, mode='same')
    threshold = float(np.percentile(projection, 10))
    is_white = projection < threshold

    gaps: List[Tuple[int, int]] = []
    in_gap, gap_start = False, 0
    for y, white in enumerate(is_white):
        if white and not in_gap:
            gap_start, in_gap = y, True
        elif not white and in_gap:
            if y - gap_start >= min_gap_height:
                gaps.append((gap_start, y))
            in_gap = False

    if not gaps:
        return [(0, height)]

    sections2: List[Tuple[int, int]] = []
    current_y = 0
    for g_start, g_end in gaps:
        if g_start - current_y >= min_section_height:
            sections2.append((current_y, g_start))
        current_y = g_end
    if height - current_y >= min_section_height:
        sections2.append((current_y, height))

    logger.debug(f"[paragraph] whitespace mode: {len(sections2)} sections")
    return sections2 if sections2 else [(0, height)]


def _sections_from_boundaries(height: int, lines: List[int]) -> List[Tuple[int, int]]:
    boundaries = [0] + lines + [height]
    return [(boundaries[i], boundaries[i + 1])
            for i in range(len(boundaries) - 1)
            if boundaries[i + 1] > boundaries[i]]


def _merge_small_sections(
    sections: List[Tuple[int, int]], min_height: int
) -> List[Tuple[int, int]]:
    if not sections:
        return sections
    result = [sections[0]]
    for y1, y2 in sections[1:]:
        prev_y1, prev_y2 = result[-1]
        if (y2 - y1 < min_height) or (prev_y2 - prev_y1 < min_height):
            result[-1] = (prev_y1, y2)
        else:
            result.append((y1, y2))
    return result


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
        section_cfg = {k: v for k, v in self.section_config.items() if k != "method"}
        if section_method == "paragraph":
            sections = detect_section_boundaries_paragraph(image, **section_cfg)
        else:
            sections = detect_section_boundaries(image, **section_cfg)
        self.timing["section_detection"] = time.time() - t0
        logger.info(f"[{self.name}] {len(sections)} sections detected (method={section_method})")

        t0 = time.time()
        full_ocr_words, ocr_conf, ocr_timing = self.ocr_backend.detect_and_recognize(
            image, image_name=image_name, enable_debug=self.debug
        )
        self.timing["ocr_full"] = time.time() - t0
        logger.info(f"[{self.name}] Full-image OCR: {len(full_ocr_words)} words")

        t0 = time.time()
        all_entities: Dict[str, Any] = {}

        use_section_ctx = self.kie_config.get("use_section_context", False)
        ctx_type = self.kie_config.get("section_context_type", "number")
        detect_actual = self.kie_config.get("detect_actual_section", False)

        for sec_idx, (y_start, y_end) in enumerate(sections, start=1):
            section_img = image[y_start:y_end, :]

            sec_words, _, _ = self.ocr_backend.detect_and_recognize(
                section_img,
                image_name=f"{image_name}_sec{sec_idx}",
                enable_debug=False,
            )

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

        self.timing["kie_sections"] = time.time() - t0

        bbox_mapping = {
            label: {"value": e.get("value", ""), "bbox": e.get("bbox", [])}
            for label, e in all_entities.items()
        }

        self.timing["total"] = time.time() - total_start
        logger.info(
            f"[{self.name}] Done: {len(bbox_mapping)} fields extracted in {self.timing['total']:.2f}s"
        )

        return self._build_output(full_ocr_words, ocr_conf, ocr_timing, all_entities, bbox_mapping)

    def _build_output(
        self,
        ocr_words: List[Dict],
        ocr_conf: float,
        ocr_timing: Dict,
        kie_entities: Dict[str, Any],
        bbox_mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "ocr": {
                "words": ocr_words,
                "confidence": ocr_conf,
                "timing": ocr_timing,
            },
            "kie": {
                "result": kie_entities,
            },
            "bbox_mapping": bbox_mapping,
            "timing": self.timing,
        }

    def _build_output_from_context(self) -> Dict[str, Any]:  # type: ignore[override]
        return self.context
