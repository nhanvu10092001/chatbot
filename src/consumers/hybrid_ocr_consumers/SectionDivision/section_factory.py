"""
Factory for creating section dividers

Usage:
    from SectionDivision import SectionFactory

    # Create line-based divider
    divider = SectionFactory.create_divider('line', config={...})

    # Create paragraph-based divider
    divider = SectionFactory.create_divider('paragraph', config={...})

    # Create model-based divider
    divider = SectionFactory.create_divider('model', config={...})

    # Use divider
    sections = divider.divide_sections(image)
"""

from typing import Any, Dict

from .abs_section_divider import SectionDivider
from .line_divider import LineBasedDivider
from .model_divider import ModelBasedDivider
from .paragraph_divider import ParagraphDivider
from .yolo_divider import YOLODivider


class SectionFactory:
    """
    Factory for creating section dividers

    Supported methods:
      - 'line': Line-based division (horizontal line detection)
      - 'paragraph': Paragraph-based division (whitespace analysis)
      - 'model': Model-based division (LayoutParser deep learning)
      - 'yolo': YOLO-based division (YOLOv10 DocLayNet)
    """

    _dividers = {
        'line': LineBasedDivider,
        'paragraph': ParagraphDivider,
        'model': ModelBasedDivider,
        'yolo': YOLODivider,
    }

    @classmethod
    def create_divider(cls, method: str, config: Dict[str, Any] = None) -> SectionDivider:
        """
        Create section divider instance

        Args:
            method: Division method ('line', 'paragraph', 'model', 'yolo')
            config: Configuration dictionary for the divider

        Returns:
            SectionDivider instance

        Raises:
            ValueError: If method is not supported

        Example:
            >>> divider = SectionFactory.create_divider('line', {
            ...     'min_line_length': 800,
            ...     'gap_threshold': 100
            ... })
            >>> sections = divider.divide_sections(image)
        """
        method = method.lower()

        if method not in cls._dividers:
            raise ValueError(
                f"Unknown section division method: '{method}'. "
                f"Supported methods: {list(cls._dividers.keys())}"
            )

        divider_class = cls._dividers[method]
        return divider_class(config or {})

    @classmethod
    def get_available_methods(cls) -> list:
        """Get list of available division methods"""
        return list(cls._dividers.keys())

    @classmethod
    def get_default_config(cls, method: str) -> Dict[str, Any]:
        """
        Get default configuration for a division method

        Args:
            method: Division method name

        Returns:
            Dictionary of default configuration values
        """
        default_configs = {
            'line': {
                'min_line_length': 800,
                'line_thickness_threshold': 5,
                'gap_threshold': 100,
                'canny_low': 50,
                'canny_high': 150,
                'hough_threshold': 100,
                'min_line_gap': 50
            },
            'paragraph': {
                'min_gap_height': 50,
                'min_section_height': 50,
                'edge_trim': 20,
                'threshold_method': 'otsu',
                'projection_smoothing': 5
            },
            'model': {
                'model_type': 'layoutparser',
                'confidence_threshold': 0.5,
                'merge_close_sections': True,
                'min_section_distance': 30
            }
        }

        return default_configs.get(method.lower(), {})


def compare_dividers(image, methods=['line', 'paragraph'], configs=None):
    """
    Compare multiple section division methods on the same image

    Args:
        image: Input document image
        methods: List of method names to compare
        configs: Dictionary mapping method names to configs

    Returns:
        Dictionary mapping method names to section lists

    Example:
        >>> results = compare_dividers(image, ['line', 'paragraph'])
        >>> print(f"Line-based: {len(results['line'])} sections")
        >>> print(f"Paragraph-based: {len(results['paragraph'])} sections")
    """
    configs = configs or {}
    results = {}

    for method in methods:
        config = configs.get(method, SectionFactory.get_default_config(method))
        divider = SectionFactory.create_divider(method, config)
        sections = divider.divide_sections(image)

        results[method] = {
            'sections': sections,
            'stats': divider.get_statistics(sections)
        }

    return results
