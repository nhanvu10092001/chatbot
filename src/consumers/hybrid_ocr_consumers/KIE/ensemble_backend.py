"""
Ensemble KIE Backend - Combines predictions from LayoutXLM and/or LiLT models.

Strategies:
- confidence_voting: per entity type, pick highest confidence (respects model_preferences)
- union: all predictions from all models, deduplicated by IoU
- weighted: model weight × confidence, pick best per entity type

Config example:
{
    "models": [
        {
            "name": "layoutxlm",
            "type": "layoutxlm",
            "model_name": "/path/to/layoutxlm/final_model",
            "label_mapping_path": "/path/to/label_mapping.json"
        },
        {
            "name": "lilt",
            "type": "lilt",
            "model_name": "/path/to/lilt/final_model",
            "label_mapping_path": "/path/to/label_mapping.json",
            "tokenizer_model": "microsoft/layoutxlm-base"
        }
    ],
    "strategy": "confidence_voting",
    "weights": {"layoutxlm": 1.0, "lilt": 1.2},
    "confidence_threshold": 0.5,
    "model_preferences": {"ApplicantName": "layoutxlm"}
}
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


class EnsembleKIEBackend:
    """
    Ensemble over LayoutXLM and/or LiLT backends.
    Interface matches LayoutLMKIEBackend / LiLTKIEBackend:
        extract_key_information(image, ocr_results, image_name) → (result_dict, avg_conf, timing)
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.backends: List[Dict[str, Any]] = []
        self.strategy = config.get("strategy", "confidence_voting")
        self.confidence_threshold = config.get("confidence_threshold", 0.5)
        self.weights = config.get("weights", {})
        self.model_preferences = config.get("model_preferences", {})
        self.initialized = False

    def initialize(self):
        if self.initialized:
            return

        from .layoutxlm_backend import LayoutLMKIEBackend
        from .lilt_backend import LiLTKIEBackend

        for model_cfg in self.config.get("models", []):
            name = model_cfg.get("name", "model")
            model_type = model_cfg.get("type", "layoutxlm").lower()

            try:
                if model_type == "lilt":
                    backend = LiLTKIEBackend({
                        "model": {
                            "base_model": model_cfg.get("model_name", ""),
                            "tokenizer_model": model_cfg.get(
                                "tokenizer_model", "microsoft/layoutxlm-base"
                            ),
                        },
                        "dataset": {
                            "label_mapping_path": model_cfg.get("label_mapping_path", "")
                        },
                        "processing": {
                            "max_sequence_length": model_cfg.get("max_seq_length", 512)
                        },
                    })
                else:
                    backend = LayoutLMKIEBackend({
                        "model_name": model_cfg.get("model_name", ""),
                        "label_mapping_path": model_cfg.get("label_mapping_path", ""),
                        "processing": {
                            "max_sequence_length": model_cfg.get("max_seq_length", 512)
                        },
                    })

                backend.initialize()
                self.backends.append({
                    "name": name,
                    "type": model_type,
                    "backend": backend,
                    "weight": self.weights.get(name, 1.0),
                })
                print(f"[EnsembleKIE] Loaded: {name} ({model_type})")

            except Exception as e:
                import traceback
                print(f"[EnsembleKIE] Failed to load {name}: {e}")
                traceback.print_exc()

        if not self.backends:
            raise RuntimeError("[EnsembleKIE] No backends loaded successfully!")

        self.initialized = True
        print(f"[EnsembleKIE] Ready with {len(self.backends)} backends, strategy={self.strategy}")

    def extract_key_information(
        self,
        image: np.ndarray,
        ocr_results: List[Dict[str, Any]],
        image_name: str = "image",
    ) -> Tuple[Dict[str, Any], float, Dict[str, float]]:
        """
        Run all sub-models and combine predictions.

        Returns:
            (result_dict, avg_confidence, timing_info)
            result_dict format: {entity_type: {"value", "bbox", "confidence"}}
        """
        if not self.initialized:
            self.initialize()

        all_predictions: List[Dict] = []

        for model_info in self.backends:
            try:
                result, conf, timing = model_info["backend"].extract_key_information(
                    image=image,
                    ocr_results=ocr_results,
                    image_name=image_name,
                )
                entities = self._to_entity_list(result, model_info["type"])
                for e in entities:
                    e["_model"] = model_info["name"]

                all_predictions.append({
                    "model": model_info["name"],
                    "entities": entities,
                    "weight": model_info["weight"],
                })
                print(f"[EnsembleKIE] {model_info['name']}: {len(entities)} entities (conf={conf:.3f})")

            except Exception as e:
                import traceback
                print(f"[EnsembleKIE] Error from {model_info['name']}: {e}")
                traceback.print_exc()

        if not all_predictions:
            return {"error": "All ensemble backends failed"}, 0.0, {}

        if self.strategy == "confidence_voting":
            combined = self._confidence_voting(all_predictions)
        elif self.strategy == "union":
            combined = self._union(all_predictions)
        elif self.strategy == "weighted":
            combined = self._weighted(all_predictions)
        else:
            combined = self._confidence_voting(all_predictions)

        # Convert to {entity_type: {"value", "bbox", "confidence"}} — matches LayoutXLM output
        result_dict: Dict[str, Any] = {}
        for e in combined:
            label = e.get("label", "O")
            if not label or label == "O":
                continue
            result_dict[label] = {
                "value": e.get("text", ""),
                "bbox": e.get("box", []),
                "confidence": e.get("confidence", 0.0),
            }

        avg_conf = (
            sum(e.get("confidence", 0.0) for e in combined) / len(combined)
            if combined else 0.0
        )
        return result_dict, avg_conf, {}

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _to_entity_list(
        self, result: Dict[str, Any], model_type: str
    ) -> List[Dict[str, Any]]:
        """
        Normalize backend output to a flat entity list:
            [{"label", "text", "box", "confidence"}, ...]
        """
        SKIP_KEYS = {"method", "processed_words", "num_entities", "error", "word_predictions"}

        if model_type == "lilt":
            # LiLT: {"document": [{"label", "text", "box", "confidence"}]}
            return [dict(e) for e in result.get("document", [])]
        else:
            # LayoutXLM: {entity_type: {"value", "bbox", "confidence"} | [...]}
            entities = []
            for label, data in result.items():
                if label in SKIP_KEYS:
                    continue
                if isinstance(data, dict):
                    entities.append({
                        "label": label,
                        "text": data.get("value", ""),
                        "box": data.get("bbox", []),
                        "confidence": data.get("confidence", 0.0),
                    })
                elif isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict):
                            entities.append({
                                "label": label,
                                "text": item.get("value", ""),
                                "box": item.get("bbox", []),
                                "confidence": item.get("confidence", 0.0),
                            })
            return entities

    def _confidence_voting(self, all_predictions: List[Dict]) -> List[Dict]:
        """Per entity type: pick highest confidence, respecting model_preferences."""
        groups: Dict[str, List[Dict]] = defaultdict(list)
        for model_pred in all_predictions:
            for e in model_pred["entities"]:
                label = e.get("label", "O")
                if label and label != "O" and e.get("confidence", 0) >= self.confidence_threshold:
                    groups[label].append(e)

        combined = []
        for label, candidates in groups.items():
            preferred = self.model_preferences.get(label)
            if preferred:
                pref = [c for c in candidates if c.get("_model") == preferred]
                pool = pref if pref else candidates
            else:
                pool = candidates
            best = max(pool, key=lambda x: x.get("confidence", 0))
            combined.append(best)
        return combined

    def _union(self, all_predictions: List[Dict]) -> List[Dict]:
        """All predictions from all models, deduplicated by IoU."""
        all_entities = [
            e
            for model_pred in all_predictions
            for e in model_pred["entities"]
            if e.get("confidence", 0) >= self.confidence_threshold
        ]
        return self._dedup_by_iou(all_entities)

    def _weighted(self, all_predictions: List[Dict]) -> List[Dict]:
        """confidence × model_weight, pick best per entity type."""
        groups: Dict[str, List[Dict]] = defaultdict(list)
        for model_pred in all_predictions:
            w = model_pred["weight"]
            for e in model_pred["entities"]:
                label = e.get("label", "O")
                if label and label != "O":
                    e_copy = dict(e)
                    e_copy["confidence"] = e.get("confidence", 0.0) * w
                    groups[label].append(e_copy)

        combined = []
        for label, candidates in groups.items():
            valid = [c for c in candidates if c.get("confidence", 0) >= self.confidence_threshold]
            if valid:
                combined.append(max(valid, key=lambda x: x.get("confidence", 0)))
        return combined

    def _dedup_by_iou(
        self, entities: List[Dict], iou_thresh: float = 0.5
    ) -> List[Dict]:
        """Remove overlapping predictions, keeping highest confidence."""
        sorted_e = sorted(entities, key=lambda x: x.get("confidence", 0), reverse=True)
        kept: List[Dict] = []
        for e in sorted_e:
            box = e.get("box", e.get("bbox", []))
            if not box:
                kept.append(e)
                continue
            overlap = any(
                self._iou(box, k.get("box", k.get("bbox", []))) > iou_thresh
                for k in kept
                if k.get("box", k.get("bbox", []))
            )
            if not overlap:
                kept.append(e)
        return kept

    def _iou(self, b1: List[float], b2: List[float]) -> float:
        x1, y1, x2, y2 = b1
        x3, y3, x4, y4 = b2
        ix1, iy1 = max(x1, x3), max(y1, y3)
        ix2, iy2 = min(x2, x4), min(y2, y4)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        inter = (ix2 - ix1) * (iy2 - iy1)
        area1 = (x2 - x1) * (y2 - y1)
        area2 = (x4 - x3) * (y4 - y3)
        union = area1 + area2 - inter
        return inter / union if union > 0 else 0.0
