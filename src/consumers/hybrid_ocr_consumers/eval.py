#!/usr/bin/env python3
"""
Evaluation script for SectionKIEPipeline — mirrors eval_pipeline.py metrics.

Computes:
  - Entity F1 (RapidFuzz field-specific normalization, match threshold=80)
  - COCO AP50:95, AP50  (entity bbox detection, --coco flag)

Usage:
    python eval.py [--env PATH] [--config NAME] [--all] [--coco] [--output-dir DIR]

    --env        path to .env file (default: example.env next to this script)
    --config     line_layoutxlm | line_lilt | paragraph_layoutxlm | paragraph_lilt
                 (default: paragraph_lilt  [BEST])
    --all        evaluate all 4 configs sequentially
    --coco       also compute COCO AP50:95 / AP50 bbox metrics
    --output-dir save per-image result JSONs here
    --image      single image filename to test (e.g. image_0021.jpg)
"""

import argparse
import glob
import json
import os
import re
import sys
import time
import unicodedata
from collections import defaultdict

import cv2
import numpy as np
from dotenv import load_dotenv
from rapidfuzz import fuzz

# ── Bootstrap ─────────────────────────────────────────────────────────────────
CONSUMER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CONSUMER_DIR)

DEFAULT_ENV      = os.path.join(CONSUMER_DIR, "example.env")
GT_ENTITY_FILE   = "~/ocr/data/relation/data/evaluation/merged_labels.json"
GT_COCO_FILE     = "~/ocr/data/relation/data/evaluation/gt_coco_format.json"

# ── Config registry (same as test_pipeline.py) ────────────────────────────────
CONFIGS = {
    "line_layoutxlm": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_line_layoutxlm.yaml"),
        "desc": "line + layoutxlm  [eval F1=0.709  AP50:95=0.595  AP50=0.748]",
    },
    "line_lilt": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_line_lilt.yaml"),
        "desc": "line + lilt       [eval F1=0.698  AP50:95=0.606  AP50=0.688]",
    },
    "paragraph_layoutxlm": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_paragraph_layoutxlm.yaml"),
        "desc": "paragraph + layoutxlm  [eval F1=0.740  AP50:95=0.608  AP50=0.758]",
    },
    "paragraph_lilt": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_paragraph_lilt.yaml"),
        "desc": "paragraph + lilt  [BEST: eval F1=0.814  AP50:95=0.643  AP50=0.730]",
    },
}

# ── Normalization (mirrors eval_pipeline.py) ──────────────────────────────────

def _norm_generic(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"\s+", "", s)

def _norm_digits(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"\D+", "", s)

def _norm_alnum(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"[^0-9A-Za-z]+", "", s)

def _norm_postal(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("〒", "")
    s = re.sub(r"\s+", "", s)
    return re.sub(r"[^0-9\-]+", "", s)

def _pick_processor(key: str):
    lk = key.lower()
    if "phone" in lk:
        return _norm_digits
    if "postal" in lk:
        return _norm_postal
    if "registrationnumber" in lk:
        return _norm_alnum
    return _norm_generic

def _score_field(key: str, gt_val, pred_val) -> float:
    if gt_val is None and pred_val is None:
        return 100.0
    if gt_val is None or pred_val is None:
        return 0.0
    proc = _pick_processor(key)
    base = fuzz.ratio(str(gt_val), str(pred_val), processor=proc)
    gt_n = proc(str(gt_val))
    pr_n = proc(str(pred_val))
    if "provincialregistrationnumber" in key.lower() and len(pr_n) >= len(gt_n) >= 3:
        return max(base, fuzz.partial_ratio(str(gt_val), str(pred_val), processor=proc))
    return base

# ── Pipeline helpers ──────────────────────────────────────────────────────────

def _expand_env(obj):
    if isinstance(obj, dict):
        return {k: _expand_env(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand_env(i) for i in obj]
    if isinstance(obj, str):
        return os.path.expandvars(obj)
    return obj

def _load_yaml(path: str) -> dict:
    import yaml
    with open(path) as f:
        return _expand_env(yaml.safe_load(f))

def _build_pipeline(cfg: dict):
    from pipeline import SectionKIEPipeline
    ocr_algo    = cfg.get("ocr_algorithm_config", {})
    ocr_backend = ocr_algo.get("provider", "paddleocr")
    ocr_cfg     = ocr_algo.get(ocr_backend, {})
    return SectionKIEPipeline(
        ocr_config=ocr_cfg,
        kie_config=dict(cfg.get("kie", {})),
        section_config=cfg.get("section", {}),
        ocr_backend_name=ocr_backend,
        debug_config=cfg.get("debug", {}),
    )

# ── Entity F1 ─────────────────────────────────────────────────────────────────

_ALL_ENTITIES = [
    "ApplicantName", "ApplicantPostalCode", "ApplicantPhoneNumbers", "ApplicantAddress",
    "ApplicantNameByKatakana", "DocumentNumbers",
    "ConstructionSupervisorDegree", "ConstructionSupervisorFullName",
    "ConstructionSupervisorArchitectOfficeName", "ConstructionSupervisorPostalCode",
    "ConstructionSupervisorAddress", "ConstructionSupervisorPhoneNumber",
    "ConstructionSupervisorDesignDocuments", "ConstructionSupervisorRegistrationNumber",
    "ConstructionSupervisorProvincialRegistrationNumber",
    "ClassificationOfConstructionBasedOnArticle10",
    "ConstructionWorkerFullName", "ConstructionWorkerOfficeName",
    "ConstructionWorkerPostalCode", "ConstructionWorkerAddress", "ConstructionWorkerPhoneNumber",
    "RepresentativeDegree", "RepresentativeFullName", "RepresentativeArchitectOfficeName",
    "RepresentativePostalCode", "RepresentativeAddress", "RepresentativePhoneNumber",
    "RepresentativeRegistrationNumber", "RepresentativeProvincialRegistrationNumber",
    "PlacenameLotnumber", "ConstructionStartDate",
    "ExpectedCompletionDateOfConstruction", "SpecificProcess",
]

def _evaluate_entities(per_image_preds: dict, gt_data: dict) -> tuple:
    entity_scores = {e: [] for e in _ALL_ENTITIES}
    results = []

    for image_name, pred in per_image_preds.items():
        if image_name not in gt_data:
            continue
        gt = gt_data[image_name]
        gt_fields = [k for k, v in gt.items() if v is not None]

        matches     = 0
        field_results = {}
        for field in gt_fields:
            score = _score_field(field, gt.get(field), pred.get(field))
            field_results[field] = round(score, 1)
            if score >= 80:
                matches += 1
            if field in entity_scores:
                entity_scores[field].append(score)

        total_pred = sum(1 for v in pred.values() if v is not None)
        total_gt   = len(gt_fields)
        precision  = matches / total_pred if total_pred > 0 else 0.0
        recall     = matches / total_gt   if total_gt   > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        results.append({
            "image":      image_name,
            "precision":  round(precision, 4),
            "recall":     round(recall, 4),
            "f1":         round(f1, 4),
            "matches":    matches,
            "predicted":  total_pred,
            "gt_fields":  total_gt,
            "field_scores": field_results,
        })

    entity_averages = {
        e: round(sum(entity_scores[e]) / len(entity_scores[e]), 1) if entity_scores[e] else 0.0
        for e in _ALL_ENTITIES
    }
    return results, entity_averages

# ── COCO AP ───────────────────────────────────────────────────────────────────

def _compute_iou(box1, box2):
    """box format: [x, y, w, h]"""
    x1, y1, w1, h1 = box1
    x2, y2, w2, h2 = box2
    xi1, yi1 = max(x1, x2), max(y1, y2)
    xi2, yi2 = min(x1 + w1, x2 + w2), min(y1 + h1, y2 + h2)
    if xi2 <= xi1 or yi2 <= yi1:
        return 0.0
    inter = (xi2 - xi1) * (yi2 - yi1)
    union = w1 * h1 + w2 * h2 - inter
    return inter / union if union > 0 else 0.0

def _evaluate_coco(per_image_bboxes: dict, gt_coco: dict) -> dict:
    """
    per_image_bboxes: {image_name: {field: [x1, y1, x2, y2]}}  — pixel coords
    Returns: {ap50_95, ap50, n_predictions}
    """
    image_id_map       = {img["filename"]: img["id"] for img in gt_coco["images"]}
    cat_name_to_id     = {c["name"]: c["id"] for c in gt_coco["categories"]}

    predictions = []
    for image_name, field_bboxes in per_image_bboxes.items():
        if image_name not in image_id_map:
            continue
        img_id = image_id_map[image_name]
        for field, bbox in field_bboxes.items():
            if field not in cat_name_to_id or not bbox or len(bbox) != 4:
                continue
            x1, y1, x2, y2 = [int(v) for v in bbox]
            predictions.append({
                "image_id":    img_id,
                "category_id": cat_name_to_id[field],
                "bbox":        [x1, y1, x2 - x1, y2 - y1],
                "score":       1.0,
            })

    gt_by_image   = defaultdict(list)
    for ann in gt_coco["annotations"]:
        gt_by_image[ann["image_id"]].append(ann)

    pred_by_image = defaultdict(list)
    for p in predictions:
        pred_by_image[p["image_id"]].append(p)
    for img_id in pred_by_image:
        pred_by_image[img_id].sort(key=lambda x: x["score"], reverse=True)

    def _ap_at_iou(thresh):
        tp = fp = gt_total = 0
        for img_id, gt_boxes in gt_by_image.items():
            preds    = pred_by_image.get(img_id, [])
            matched  = [False] * len(gt_boxes)
            gt_total += len(gt_boxes)
            for pred in preds:
                best_iou, best_j = 0.0, -1
                for j, gt in enumerate(gt_boxes):
                    if matched[j] or gt["category_id"] != pred["category_id"]:
                        continue
                    iou = _compute_iou(pred["bbox"], gt["bbox"])
                    if iou > best_iou:
                        best_iou, best_j = iou, j
                if best_iou >= thresh and best_j >= 0:
                    matched[best_j] = True
                    tp += 1
                else:
                    fp += 1
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        return prec

    iou_thresholds = np.arange(0.5, 1.0, 0.05)
    precisions     = [_ap_at_iou(t) for t in iou_thresholds]

    return {
        "ap50_95":       round(float(np.mean(precisions)), 4),
        "ap50":          round(precisions[0], 4),
        "n_predictions": len(predictions),
    }

# ── Main eval loop ────────────────────────────────────────────────────────────

def run_eval(
    config_name: str,
    image_paths: list,
    gt_data: dict,
    gt_coco: dict | None,
    output_dir: str | None,
) -> dict:
    cfg_meta = CONFIGS[config_name]
    cfg      = _load_yaml(cfg_meta["yaml"])

    print(f"\n{'='*70}")
    print(f"  Config : {config_name}")
    print(f"  Desc   : {cfg_meta['desc']}")
    print(f"  Images : {len(image_paths)}")
    print(f"{'='*70}")

    pipeline = _build_pipeline(cfg)

    per_image_preds  = {}   # {image_name: {field: value_str}}
    per_image_bboxes = {}   # {image_name: {field: [x1,y1,x2,y2]}}

    for i, img_path in enumerate(sorted(image_paths), 1):
        image_name = os.path.splitext(os.path.basename(img_path))[0]
        image = cv2.imread(img_path)
        if image is None:
            print(f"  [{i}/{len(image_paths)}] SKIP (unreadable): {img_path}")
            continue

        t0      = time.time()
        result  = pipeline.run(image=image, image_name=image_name)
        elapsed = time.time() - t0

        entities     = result.get("kie",  {}).get("result", {})
        bbox_mapping = result.get("bbox_mapping", {})

        pred_values = {f: d.get("value") for f, d in entities.items() if d.get("value")}
        pred_bboxes = {f: d.get("bbox")  for f, d in bbox_mapping.items() if d.get("bbox")}

        per_image_preds[image_name]  = pred_values
        per_image_bboxes[image_name] = pred_bboxes

        n_matched_gt = sum(1 for f in pred_values if image_name in gt_data and
                           _score_field(f, gt_data[image_name].get(f), pred_values[f]) >= 80)
        print(f"  [{i:>2}/{len(image_paths)}] {image_name}  {elapsed:.1f}s"
              f"  entities={len(entities)}  gt_match≥80={n_matched_gt}")

        if output_dir:
            os.makedirs(os.path.join(output_dir, config_name), exist_ok=True)
            out_path = os.path.join(output_dir, config_name, f"{image_name}_result.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"entities": pred_values, "bboxes": pred_bboxes,
                     "timing": result.get("timing", {})},
                    f, ensure_ascii=False, indent=2,
                )

    # ── Entity F1 ─────────────────────────────────────────────────────────────
    ent_results, entity_averages = _evaluate_entities(per_image_preds, gt_data)
    n = len(ent_results)
    avg_p  = sum(r["precision"] for r in ent_results) / n if n else 0.0
    avg_r  = sum(r["recall"]    for r in ent_results) / n if n else 0.0
    avg_f1 = sum(r["f1"]        for r in ent_results) / n if n else 0.0

    print(f"\n  === ENTITY EXTRACTION (RapidFuzz, threshold=80) ===")
    print(f"  Images    : {n}")
    print(f"  Precision : {avg_p:.3f}")
    print(f"  Recall    : {avg_r:.3f}")
    print(f"  F1        : {avg_f1:.3f}")
    print(f"\n  Per-entity averages:")
    for entity, score in sorted(entity_averages.items()):
        bar = "█" * int(score / 5)
        print(f"    {entity:<55} {score:>5.1f}  {bar}")

    # ── COCO ──────────────────────────────────────────────────────────────────
    coco_metrics = None
    if gt_coco is not None:
        coco_metrics = _evaluate_coco(per_image_bboxes, gt_coco)
        print(f"\n  === COCO BBOX DETECTION ===")
        print(f"  AP50:95   : {coco_metrics['ap50_95']:.3f}")
        print(f"  AP50      : {coco_metrics['ap50']:.3f}")
        print(f"  Preds     : {coco_metrics['n_predictions']}")

    return {
        "config":           config_name,
        "n_images":         n,
        "entity_f1":        round(avg_f1, 4),
        "entity_precision": round(avg_p,  4),
        "entity_recall":    round(avg_r,  4),
        "coco":             coco_metrics,
        "per_image":        ent_results,
        "entity_averages":  entity_averages,
    }

# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Eval SectionKIEPipeline — Entity F1 + COCO AP")
    parser.add_argument("--env",        default=DEFAULT_ENV,
                        help="Path to .env file (default: example.env)")
    parser.add_argument("--config",     default="paragraph_lilt",
                        choices=list(CONFIGS.keys()),
                        help="Config name (default: paragraph_lilt)")
    parser.add_argument("--all",        action="store_true",
                        help="Evaluate all 4 configs sequentially")
    parser.add_argument("--coco",       action="store_true",
                        help="Also compute COCO AP50:95 / AP50")
    parser.add_argument("--output-dir", default=None,
                        help="Directory to save per-image result JSONs")
    parser.add_argument("--image",      default=None,
                        help="Single image filename, e.g. image_0021.jpg")
    args = parser.parse_args()

    load_dotenv(args.env, override=False)

    images_dir = os.getenv("SAMPLE_DOCUMENT_PATH", "~/ocr/data/relation/images")
    if args.image:
        image_paths = [os.path.join(images_dir, args.image)]
    else:
        image_paths = sorted(
            glob.glob(os.path.join(images_dir, "*.jpg")) +
            glob.glob(os.path.join(images_dir, "*.png"))
        )

    if not image_paths:
        print(f"ERROR: no images found in {images_dir}")
        sys.exit(1)

    print(f"Images dir : {images_dir}")
    print(f"Found      : {len(image_paths)} image(s)")

    gt_data = json.load(open(GT_ENTITY_FILE, encoding="utf-8"))
    gt_coco = json.load(open(GT_COCO_FILE,   encoding="utf-8")) if args.coco else None

    configs_to_run = list(CONFIGS.keys()) if args.all else [args.config]
    summaries = []

    for config_name in configs_to_run:
        summary = run_eval(config_name, image_paths, gt_data, gt_coco, args.output_dir)
        summaries.append(summary)

    # ── Summary table ─────────────────────────────────────────────────────────
    if len(summaries) > 1:
        print(f"\n{'='*70}")
        print("  SUMMARY")
        print(f"{'='*70}")
        hdr = f"  {'Config':<25}  {'F1':>6}  {'Prec':>6}  {'Recall':>6}"
        if gt_coco:
            hdr += f"  {'AP50:95':>8}  {'AP50':>6}"
        print(hdr)
        print("  " + "-" * (len(hdr) - 2))
        for s in summaries:
            row = (f"  {s['config']:<25}  {s['entity_f1']:>6.3f}"
                   f"  {s['entity_precision']:>6.3f}  {s['entity_recall']:>6.3f}")
            if gt_coco and s["coco"]:
                row += f"  {s['coco']['ap50_95']:>8.3f}  {s['coco']['ap50']:>6.3f}"
            print(row)
        print()


if __name__ == "__main__":
    main()
