import os
import time
from datetime import datetime
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image

from .ocr_backend import OCRBackend


class EasyOCRBackend(OCRBackend):
    """EasyOCR backend"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config, "easyocr")
        self.reader = None
    
    def initialize(self):
        """Initialize EasyOCR"""
        if self.initialized:
            return
            
        try:
            import easyocr

            # Get language configuration
            languages = self.config.get('languages', ['en'])
            
            # Initialize EasyOCR Reader
            self.reader = easyocr.Reader(
                languages,
                gpu=self.config.get('use_gpu', True)
            )
            
            self.initialized = True
            print(f"✓ {self.name} initialized successfully with languages: {languages}")
            
        except ImportError:
            print("❌ EasyOCR not installed. Install with: pip install easyocr")
            raise
        except Exception as e:
            print(f"❌ Failed to initialize {self.name}: {e}")
            raise
    
    def detect_and_recognize(self, image: np.ndarray, image_name: str = "image", enable_debug: bool = None) -> Tuple[List[Dict], float, Dict[str, float]]:
        """Detect and recognize text using EasyOCR"""
        start_time = time.time()
        
        # Run OCR with paragraph merging parameters
        detection_start = time.time()
        
        # Get paragraph merging parameters from config
        processing_config = self.config.get('processing', {})
        paragraph = processing_config.get('paragraph', False)
        x_ths = processing_config.get('x_ths', 1.0)
        y_ths = processing_config.get('y_ths', 1.0) 
        text_threshold = processing_config.get('text_threshold', 0.7)
        
        results = self.reader.readtext(
            image,
            paragraph=paragraph,
            x_ths=x_ths,
            y_ths=y_ths,
            text_threshold=text_threshold
        )
        detection_time = time.time() - detection_start
        
        # Process results
        words = []
        total_confidence = 0
        
        for result in results:
            if text_threshold is None: 
                bbox_points, text, confidence = result 
            else:
                if len(result) == 3:
                    bbox_points, text, confidence = result  
                else:
                    bbox_points, text = result
                    confidence = text_threshold 
            
            # Convert bbox points to x1,y1,x2,y2 format
            x_coords = [p[0] for p in bbox_points]
            y_coords = [p[1] for p in bbox_points]
            
            x1, y1 = min(x_coords) / image.shape[1], min(y_coords) / image.shape[0]
            x2, y2 = max(x_coords) / image.shape[1], max(y_coords) / image.shape[0]
            
            words.append({
                'text': text,
                'bbox': [x1, y1, x2, y2],
                'confidence': confidence
            })
            
            total_confidence += confidence
        
        total_time = time.time() - start_time
        avg_confidence = total_confidence / len(words) if words else 0.0
        
        timing_info = {
            'detection_time': detection_time,
            'recognition_time': detection_time,
            'total_time': total_time
        }
        
        # Save debug visualization if enabled
        debug_paths = self._save_debug_visualization(image, words, image_name, enable_debug)
        if debug_paths:
            timing_info['debug_paths'] = debug_paths
        
        return words, avg_confidence, timing_info