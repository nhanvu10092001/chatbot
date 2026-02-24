"""
Section Division Factory

Factory pattern for document section division with multiple methods:
  - Line-based: Detect horizontal lines (borders, separators)
  - Paragraph-based: Analyze whitespace gaps between paragraphs
  - Model-based: Use deep learning for paragraph segmentation (LayoutParser)
  - YOLO-based: Use YOLOv10 trained on DocLayNet dataset

Pipeline: Section Division → OCR → KIE

Usage:
    from SectionDivision import SectionFactory
    
    # Create divider
    divider = SectionFactory.create_divider('yolo', config={
        'model_variant': 'yolov10x',
        'confidence_threshold': 0.5
    })
    
    # Divide sections
    import cv2
    image = cv2.imread('document.jpg')
    sections = divider.divide_sections(image)
    
    # Get section images
    for i, (y_start, y_end) in enumerate(sections):
        section_img = divider.get_section_image(image, y_start, y_end)
        cv2.imwrite(f'section_{i}.jpg', section_img)
"""

from .abs_section_divider import SectionDivider
from .line_divider import LineBasedDivider
from .model_divider import ModelBasedDivider
from .paragraph_divider import ParagraphDivider
from .section_factory import SectionFactory, compare_dividers
from .yolo_divider import YOLODivider

__all__ = [
    'SectionDivider',
    'LineBasedDivider',
    'ParagraphDivider',
    'ModelBasedDivider',
    'YOLODivider',
    'SectionFactory',
    'compare_dividers'
]

__version__ = '1.0.0'
