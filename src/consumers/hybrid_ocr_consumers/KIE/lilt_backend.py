"""
LiLT KIE Backend - Language-Independent Layout Transformer

Key differences from LayoutXLM:
- NO image input (no pixel_values, no feature_extractor)
- Uses LiltForTokenClassification from transformers
- For Japanese: use lilt-infoxlm-base with LayoutXLMTokenizerFast
- Much faster inference (no image processing)

Model options:
- SCUT-DLVCLab/lilt-infoxlm-base: Multilingual (Japanese included)
- SCUT-DLVCLab/lilt-roberta-en-base: English only
"""

import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
from PIL import Image as PILImage
from transformers import (
    AutoConfig,
    AutoModelForTokenClassification,
    LayoutXLMTokenizerFast,
    LiltForTokenClassification,
)

from .kie_backend import KIEBackend


def normalize_box(box, width, height):
    """Normalize bbox from pixel coordinates to [0, 1000] range (clamped).

    Enforces x0 <= x1 and y0 <= y1 to prevent negative widths/heights,
    which would cause invalid embedding indices in LiLT's layout embeddings.
    """
    if width == 0 or height == 0:
        return [0, 0, 0, 0]

    x0, y0, x1, y1 = float(box[0]), float(box[1]), float(box[2]), float(box[3])
    # Ensure proper ordering — OCR may return inverted coordinates
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    return [
        min(1000, max(0, int(1000 * x0 / width))),
        min(1000, max(0, int(1000 * y0 / height))),
        min(1000, max(0, int(1000 * x1 / width))),
        min(1000, max(0, int(1000 * y1 / height))),
    ]


def prepare_words_boxes(ocr_results: List[Dict[str, Any]]) -> Tuple[List[str], List[List[int]]]:
    """Prepare words and boxes from OCR results."""
    words = []
    boxes = []

    for wd in ocr_results:
        text = (wd.get("text") or "").strip()
        bbox = wd.get("bbox", [])

        if not text or not bbox:
            continue

        if isinstance(bbox[0], (list, tuple)):
            xs = [p[0] for p in bbox]
            ys = [p[1] for p in bbox]
            box = [min(xs), min(ys), max(xs), max(ys)]
        else:
            box = bbox[:4]

        words.append(text)
        boxes.append(box)

    return words, boxes


class LiLTKIEBackend(KIEBackend):
    """
    LiLT-based Key Information Extraction Backend.

    LiLT = Language-Independent Layout Transformer
    - NO image processing required (faster!)
    - Uses text + layout (bbox) only
    - Multilingual support via lilt-infoxlm-base

    Config structure:
    {
        "model": {
            "base_model": "SCUT-DLVCLab/lilt-infoxlm-base",  # or your trained checkpoint
            "tokenizer_model": "microsoft/layoutxlm-base"    # For Japanese/multilingual
        },
        "dataset": {
            "label_mapping_path": "/path/to/label_mapping.json"
        },
        "processing": {
            "confidence_threshold": 0.7,
            "max_sequence_length": 512
        }
    }
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config, "lilt")
        self.model = None
        self.tokenizer = None
        self.id2label = None
        self.label2id = None
        self.has_lilt = False
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    def initialize(self):
        if self.initialized:
            return

        try:
            base_model = self.config.get("model", {}).get("base_model", "SCUT-DLVCLab/lilt-infoxlm-base")
            tokenizer_model = self.config.get("model", {}).get("tokenizer_model", "microsoft/layoutxlm-base")

            label_mapping_path = self.config.get("dataset", {}).get("label_mapping_path", "")
            if label_mapping_path and os.path.exists(label_mapping_path):
                with open(label_mapping_path, 'r') as f:
                    mapping = json.load(f)
                    self.label2id = mapping['label2id']
                    self.id2label = {int(k): v for k, v in mapping['id2label'].items()}

            try:
                self.tokenizer = LayoutXLMTokenizerFast.from_pretrained(tokenizer_model)
            except Exception:
                self.tokenizer = LayoutXLMTokenizerFast.from_pretrained("microsoft/layoutxlm-base")

            if self.label2id is not None:
                num_labels = len(self.label2id)

                if os.path.exists(base_model):
                    config = AutoConfig.from_pretrained(
                        base_model,
                        num_labels=num_labels,
                        id2label=self.id2label,
                        label2id=self.label2id,
                    )
                    self.model = LiltForTokenClassification.from_pretrained(
                        base_model,
                        config=config,
                        ignore_mismatched_sizes=True,
                    )
                else:
                    config = AutoConfig.from_pretrained(
                        base_model,
                        num_labels=num_labels,
                        id2label=self.id2label,
                        label2id=self.label2id,
                    )
                    self.model = LiltForTokenClassification.from_pretrained(
                        base_model,
                        config=config,
                        ignore_mismatched_sizes=True,
                    )
            else:
                self.model = LiltForTokenClassification.from_pretrained(base_model)
                self.id2label = self.model.config.id2label
                self.label2id = self.model.config.label2id
                if isinstance(list(self.id2label.keys())[0], str):
                    self.id2label = {int(k): v for k, v in self.id2label.items()}

            self.model.to(self.device)
            self.model.eval()

            self.has_lilt = True
            self.initialized = True

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.has_lilt = False
            self.model = None
            self.tokenizer = None
            self.initialized = True

    def load_checkpoint(self, checkpoint_path: str, label_mapping_path: str = None):
        """Load a trained checkpoint."""
        try:
            if label_mapping_path and os.path.exists(label_mapping_path):
                with open(label_mapping_path, 'r') as f:
                    mapping = json.load(f)
                    self.label2id = mapping['label2id']
                    self.id2label = {int(k): v for k, v in mapping['id2label'].items()}

            tokenizer_model = self.config.get("model", {}).get("tokenizer_model", "microsoft/layoutxlm-base")
            self.tokenizer = LayoutXLMTokenizerFast.from_pretrained(tokenizer_model)

            num_labels = len(self.label2id) if self.label2id else 33
            config = AutoConfig.from_pretrained(
                checkpoint_path,
                num_labels=num_labels,
                id2label=self.id2label,
                label2id=self.label2id,
            )
            self.model = LiltForTokenClassification.from_pretrained(
                checkpoint_path,
                config=config,
                ignore_mismatched_sizes=True,
            )

            self.model.to(self.device)
            self.model.eval()

            self.has_lilt = True
            self.initialized = True

        except Exception as e:
            import traceback
            traceback.print_exc()

    def extract_key_information(
        self,
        image: np.ndarray,
        ocr_results: List[Dict],
        image_name: str = "image",
    ) -> Tuple[Dict[str, Any], float, Dict[str, float]]:
        """
        Extract key information from OCR results.

        NOTE: LiLT doesn't use the image directly - only for dimension info!

        Args:
            image: Input image (only used for dimensions)
            ocr_results: List of OCR results with 'text' and 'bbox'
            image_name: Optional image name

        Returns:
            Tuple of (extracted_fields, confidence, timing_info)
        """
        start_time = time.time()

        try:
            if not self.initialized:
                self.initialize()

            if not self.has_lilt or self.model is None or self.tokenizer is None:
                return self._fallback_extraction(ocr_results, start_time)

            words, boxes = prepare_words_boxes(ocr_results)
            if not words:
                return (
                    {"error": "No valid text/boxes for LiLT."},
                    0.0,
                    {"extraction_time": time.time() - start_time, "total_time": time.time() - start_time},
                )

            if isinstance(image, np.ndarray):
                height, width = image.shape[:2]
            else:
                width, height = image.size

            norm_boxes = [normalize_box(b, width, height) for b in boxes]

            max_len = self.config.get("processing", {}).get("max_sequence_length", 512)

            encoding = self.tokenizer(
                words,
                boxes=norm_boxes,
                is_split_into_words=True,
                truncation=True,
                padding='max_length',
                max_length=max_len,
                return_tensors='pt',
            )

            vocab_size = self.model.config.vocab_size
            max_2d_pos = getattr(self.model.config, 'max_2d_position_embeddings', 1024)

            input_ids = encoding['input_ids']
            if input_ids.max() >= vocab_size:
                import warnings
                warnings.warn(
                    f"input_ids max value {input_ids.max().item()} >= vocab_size {vocab_size}. "
                    "Clamping — check tokenizer/model vocab compatibility."
                )
                input_ids = input_ids.clamp(0, vocab_size - 1)

            bbox = encoding['bbox'].long()
            if bbox.max() >= max_2d_pos:
                import warnings
                warnings.warn(
                    f"bbox max value {bbox.max().item()} >= max_2d_position_embeddings {max_2d_pos}. "
                    "Clamping bbox coordinates."
                )
                bbox = bbox.clamp(0, max_2d_pos - 1)
            # Ensure x1 >= x0 and y1 >= y0 so LiLT's width/height embeddings
            # (bbox[:,.,2]-bbox[:,.,0] and bbox[:,.,3]-bbox[:,.,1]) are non-negative.
            bbox[:, :, 2] = torch.maximum(bbox[:, :, 2], bbox[:, :, 0])
            bbox[:, :, 3] = torch.maximum(bbox[:, :, 3], bbox[:, :, 1])

            inputs = {
                'input_ids': input_ids.to(self.device),
                'attention_mask': encoding['attention_mask'].to(self.device),
                'bbox': bbox.to(self.device),
            }

            with torch.no_grad():
                outputs = self.model(**inputs)
                logits = outputs.logits

            word_ids = encoding.word_ids()

            extracted_fields, avg_conf, word_predictions = self._decode_predictions(
                words, boxes, logits, word_ids
            )

            extracted_fields['word_predictions'] = word_predictions

        except Exception as e:
            import traceback
            traceback.print_exc()
            return self._fallback_extraction(ocr_results, start_time)

        total_time = time.time() - start_time
        return (
            extracted_fields,
            avg_conf,
            {"extraction_time": total_time, "total_time": total_time},
        )

    def _decode_predictions(
        self,
        words: List[str],
        boxes: List[List[int]],
        logits: torch.Tensor,
        word_ids: List[Optional[int]],
    ) -> Tuple[Dict[str, Any], float, List[Dict]]:
        """Decode model predictions into extracted entities."""

        probs = torch.softmax(logits, dim=-1)
        predictions = torch.argmax(logits, dim=-1)

        word_predictions = []
        seen_word_ids = set()

        for token_idx, word_idx in enumerate(word_ids):
            if word_idx is None or word_idx in seen_word_ids:
                continue

            seen_word_ids.add(word_idx)

            if word_idx < len(words):
                pred_label_id = predictions[0, token_idx].item()
                pred_label = self.id2label.get(pred_label_id, 'O')
                confidence = probs[0, token_idx, pred_label_id].item()

                word_predictions.append({
                    'word': words[word_idx],
                    'box': boxes[word_idx],
                    'label': pred_label,
                    'confidence': confidence,
                })

        entities = []
        current_entity = None

        for pred in word_predictions:
            label = pred['label']

            if label == 'O':
                if current_entity:
                    entities.append(current_entity)
                    current_entity = None
                continue

            clean_label = label.split('-', 1)[-1] if '-' in label else label

            if current_entity and current_entity['label'] == clean_label:
                current_entity['text'] += ' ' + pred['word']
                current_entity['box'] = [
                    min(current_entity['box'][0], pred['box'][0]),
                    min(current_entity['box'][1], pred['box'][1]),
                    max(current_entity['box'][2], pred['box'][2]),
                    max(current_entity['box'][3], pred['box'][3]),
                ]
                current_entity['confidence'] = (current_entity['confidence'] + pred['confidence']) / 2
            else:
                if current_entity:
                    entities.append(current_entity)
                current_entity = {
                    'label': clean_label,
                    'text': pred['word'],
                    'box': pred['box'].copy(),
                    'confidence': pred['confidence'],
                }

        if current_entity:
            entities.append(current_entity)

        confidences = [e['confidence'] for e in entities]
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0

        # Build result in the same field-keyed format as LayoutXLMBackend so that
        # section_kie_pipeline.py can iterate result.items() uniformly.
        # Multiple spans of the same label → list; single span → dict directly.
        entities_by_type: Dict[str, list] = {}
        for e in entities:
            entities_by_type.setdefault(e['label'], []).append(e)

        result: Dict[str, Any] = {}
        for ent_type, ent_list in entities_by_type.items():
            if len(ent_list) == 1:
                e = ent_list[0]
                result[ent_type] = {
                    "value": e["text"],
                    "bbox": e["box"],
                    "confidence": e["confidence"],
                }
            else:
                result[ent_type] = [
                    {"value": e["text"], "bbox": e["box"], "confidence": e["confidence"]}
                    for e in ent_list
                ]

        return result, avg_conf, word_predictions

    def _fallback_extraction(self, ocr_results: List[Dict], start_time: float):
        """Fallback when model is not available."""
        return (
            {"error": "LiLT model not initialized", "document": []},
            0.0,
            {"extraction_time": time.time() - start_time, "total_time": time.time() - start_time},
        )

    @property
    def supported_languages(self) -> List[str]:
        return ["ja", "en", "zh", "ko", "de", "fr", "es", "pt", "it"]
