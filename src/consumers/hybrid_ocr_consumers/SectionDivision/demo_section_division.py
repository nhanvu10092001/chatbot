#!/usr/bin/env python3
"""
Demo script for Section Division Factory

Test all division methods and compare results
"""

import os
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from SectionDivision import SectionFactory, compare_dividers


def demo_single_method(image_path: str, method: str = 'paragraph'):
    """Demo a single division method"""
    image = cv2.imread(image_path)
    if image is None:
        return

    config = SectionFactory.get_default_config(method)
    divider = SectionFactory.create_divider(method, config)

    sections = divider.divide_sections(image)

    vis_image = divider.visualize_sections(image, sections)
    output_path = f"section_division_{method}_demo.jpg"
    cv2.imwrite(output_path, vis_image)

    output_dir = f"sections_{method}"
    os.makedirs(output_dir, exist_ok=True)

    for i, (y_start, y_end) in enumerate(sections, 1):
        section_img = divider.get_section_image(image, y_start, y_end)
        section_path = os.path.join(output_dir, f"section_{i:02d}.jpg")
        cv2.imwrite(section_path, section_img)


def demo_compare_methods(image_path: str):
    """Compare all division methods"""
    image = cv2.imread(image_path)
    if image is None:
        return

    methods = ['line', 'paragraph']
    results = compare_dividers(image, methods)

    height = image.shape[0]
    width = image.shape[1]
    half_width = width // 2

    comparison_image = image.copy()

    line_sections = results['line']['sections']
    for y_start, y_end in line_sections:
        cv2.line(comparison_image, (0, y_start), (half_width, y_start), (0, 255, 0), 2)
    cv2.putText(comparison_image, "Line-based", (20, 50),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

    para_sections = results['paragraph']['sections']
    for y_start, y_end in para_sections:
        cv2.line(comparison_image, (half_width, y_start), (width, y_start), (255, 0, 0), 2)
    cv2.putText(comparison_image, "Paragraph-based", (half_width + 20, 50),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 0, 0), 2)

    cv2.line(comparison_image, (half_width, 0), (half_width, height), (255, 255, 255), 3)

    output_path = "section_division_comparison.jpg"
    cv2.imwrite(output_path, comparison_image)


if __name__ == "__main__":
    image_path = sys.argv[1] if len(sys.argv) > 1 else ""

    if not os.path.exists(image_path):
        sys.exit(1)

    demo_single_method(image_path, 'line')
    demo_single_method(image_path, 'paragraph')

    demo_compare_methods(image_path)
