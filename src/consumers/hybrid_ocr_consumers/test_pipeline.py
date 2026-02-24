#!/usr/bin/env python3
"""
Test script for SectionKIEPipeline — mirrors eval_pipeline.py behaviour,
runs on SAMPLE_DOCUMENT_PATH images defined in example.env.

Usage:
    python test_pipeline.py [--env PATH] [--config NAME] [--image NAME]

    --env     path to .env file (default: example.env next to this script)
    --config  one of: line_layoutxlm, line_lilt, paragraph_layoutxlm,
              paragraph_lilt  (default: run all 4)
    --image   single image filename to test (e.g. image_0021.jpg),
              default: all images in SAMPLE_DOCUMENT_PATH
"""

import argparse
import glob
import json
import os
import sys
import time

import cv2
from dotenv import load_dotenv

# ── Bootstrap: load env FIRST so const.py reads correct values ────────────────
CONSUMER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CONSUMER_DIR)

DEFAULT_ENV = os.path.join(CONSUMER_DIR, "example.env")

# ── Config registry ───────────────────────────────────────────────────────────
CONFIGS = {
    "line_layoutxlm": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_line_layoutxlm.yaml"),
        "desc": "line division + layoutxlm_multi_method",
    },
    "line_lilt": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_line_lilt.yaml"),
        "desc": "line division + lilt_multi_method",
    },
    "paragraph_layoutxlm": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_paragraph_layoutxlm.yaml"),
        "desc": "paragraph division + layoutxlm_multi_method",
    },
    "paragraph_lilt": {
        "yaml": os.path.join(CONSUMER_DIR, "config", "section_kie_config_paragraph_lilt.yaml"),
        "desc": "paragraph division + lilt_multi_method  [BEST: F1=0.814]",
    },
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _expand_env(obj):
    if isinstance(obj, dict):
        return {k: _expand_env(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand_env(i) for i in obj]
    if isinstance(obj, str):
        return os.path.expandvars(obj)
    return obj


def load_yaml_config(yaml_path: str) -> dict:
    import yaml
    with open(yaml_path) as f:
        return _expand_env(yaml.safe_load(f))


def build_pipeline(cfg: dict):
    from pipeline import SectionKIEPipeline

    ocr_algo       = cfg.get("ocr_algorithm_config", {})
    ocr_backend    = ocr_algo.get("provider", "paddleocr")
    ocr_cfg        = ocr_algo.get(ocr_backend, {})
    kie_cfg        = dict(cfg.get("kie", {}))
    section_cfg    = cfg.get("section", {})
    debug_cfg      = cfg.get("debug", {})

    return SectionKIEPipeline(
        ocr_config=ocr_cfg,
        kie_config=kie_cfg,
        section_config=section_cfg,
        ocr_backend_name=ocr_backend,
        debug_config=debug_cfg,
    )


def run_on_images(config_name: str, image_paths: list[str]) -> list[dict]:
    cfg_meta = CONFIGS[config_name]
    cfg      = load_yaml_config(cfg_meta["yaml"])

    print(f"\n{'='*68}")
    print(f"  Config : {config_name}")
    print(f"  Desc   : {cfg_meta['desc']}")
    print(f"  Images : {len(image_paths)}")
    print(f"{'='*68}")

    pipeline = build_pipeline(cfg)
    records  = []

    for i, img_path in enumerate(sorted(image_paths), 1):
        image_name = os.path.splitext(os.path.basename(img_path))[0]
        image = cv2.imread(img_path)
        if image is None:
            print(f"  [{i}/{len(image_paths)}] SKIP (unreadable): {img_path}")
            continue

        print(f"\n  [{i}/{len(image_paths)}] {image_name}  ({image.shape[1]}x{image.shape[0]})")

        t0     = time.time()
        result = pipeline.run(image=image, image_name=image_name)
        elapsed = time.time() - t0

        entities    = result.get("kie", {}).get("result", {})
        bbox_mapping = result.get("bbox_mapping", {})

        print(f"    ⏱  {elapsed:.2f}s   |  Entities: {len(entities)}")
        for field, data in sorted(entities.items()):
            val  = data.get("value", "")
            conf = data.get("confidence", 0.0)
            bbox = bbox_mapping.get(field, {}).get("bbox", [])
            bbox_str = f"  bbox={bbox}" if bbox else ""
            print(f"    [{conf:.2f}] {field:<38} = {val!r}{bbox_str}")

        if not entities:
            print("    (no entities extracted)")

        records.append({
            "image_name": image_name,
            "entities":   {k: v.get("value") for k, v in entities.items()},
            "n_entities": len(entities),
            "elapsed_s":  round(elapsed, 2),
        })

    return records


def print_summary(all_results: dict[str, list[dict]]):
    print(f"\n{'='*68}")
    print("  SUMMARY")
    print(f"{'='*68}")
    print(f"  {'Config':<25}  {'Images':>6}  {'Avg entities':>13}  {'Avg time':>9}")
    print(f"  {'-'*25}  {'-'*6}  {'-'*13}  {'-'*9}")
    for name, records in all_results.items():
        if not records:
            continue
        avg_ent  = sum(r["n_entities"] for r in records) / len(records)
        avg_time = sum(r["elapsed_s"]  for r in records) / len(records)
        print(f"  {name:<25}  {len(records):>6}  {avg_ent:>13.1f}  {avg_time:>8.2f}s")
    print()


def main():
    parser = argparse.ArgumentParser(description="Test SectionKIEPipeline on eval dataset")
    parser.add_argument("--env",    default=DEFAULT_ENV,
                        help="Path to .env file (default: example.env)")
    parser.add_argument("--config", default=None, choices=list(CONFIGS.keys()),
                        help="Run a single config (default: all 4)")
    parser.add_argument("--image",  default=None,
                        help="Single image filename, e.g. image_0021.jpg")
    args = parser.parse_args()

    # Load env file — must happen before any import that reads os.environ
    load_dotenv(args.env, override=False)

    images_dir = os.getenv("SAMPLE_DOCUMENT_PATH", "~/ocr/data/relation/images")
    if args.image:
        image_paths = [os.path.join(images_dir, args.image)]
    else:
        image_paths = sorted(glob.glob(os.path.join(images_dir, "*.jpg")) +
                             glob.glob(os.path.join(images_dir, "*.png")))

    if not image_paths:
        print(f"ERROR: no images found in {images_dir}")
        sys.exit(1)

    print(f"Images dir : {images_dir}")
    print(f"Found      : {len(image_paths)} image(s)")

    configs_to_run = [args.config] if args.config else list(CONFIGS.keys())
    all_results: dict[str, list] = {}

    for name in configs_to_run:
        all_results[name] = run_on_images(name, image_paths)

    if len(configs_to_run) > 1:
        print_summary(all_results)


if __name__ == "__main__":
    main()
