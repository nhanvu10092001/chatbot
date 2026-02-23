
from .bbox_mapper_backend import BBoxMapperBackend
from typing import Any, Dict
from .bbox_mapper_backend import BBoxMapperBackend
import unicodedata
import math
import numpy as np
import logging
import cv2
import os
import json
from datetime import datetime
from rapidfuzz import fuzz
from paddleocr import PaddleOCR

logger = logging.getLogger(__name__)


class ExhaustiveMapperBackend(BBoxMapperBackend):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config or {}, name="exhaustive_mapper")
        # Score weights from config (default: 0.5 each)
        self.distance_weight = self.config.get("distance_weight", 0.5)
        self.similarity_weight = self.config.get("similarity_weight", 0.5)
        self.y_tolerance = self.config.get("y_tolerance", 15)

    def initialize(self) -> None:
        if self.initialized:
            return
        
        self.initialized = True
        logger.info(f"{self.name} initialized successfully")

    def normalize_text_to_fullwidth(self, text: str):
        text = unicodedata.normalize('NFKC', str(text))
        return text
    
    def filtered_noise(self, pred_text:str, ocr_results: list):
        unique_pred_characters = set(pred_text)
        filtered = []

        for item in ocr_results:
            rec_text = set(item['text'])
            overlap = unique_pred_characters & rec_text 
            if len(overlap) >= 1:
                filtered.append(item)

        return filtered
    
    def calculate_y_center(self, filtered_ocr_results: list):
        for item in filtered_ocr_results:
            rec_bbox = item['bbox']
            _, y1, _, y2 = rec_bbox[0], rec_bbox[1], rec_bbox[2], rec_bbox[3]
            y_center = (y1 + y2) / 2
            item['y_center'] = y_center
        return filtered_ocr_results
    
    def group_boxes_by_y_center(self, boxes, y_tolerance=20):
        if not boxes:
            return []
        
        lines = []
        
        for box in boxes:
            y_center = box['y_center']
            
            found_line = None
            min_diff = float('inf')
            
            for line in lines:
                diff = abs(line['y_avg'] - y_center)
                
                if diff <= y_tolerance and diff < min_diff:
                    min_diff = diff
                    found_line = line
            
            if found_line:
                found_line['boxes'].append(box)
                all_y = [b['y_center'] for b in found_line['boxes']]
                found_line['y_avg'] = sum(all_y) / len(all_y)
            else:
                lines.append({
                    'y_avg': y_center,
                    'boxes': [box],
                    'line_id': len(lines)
                })
        
        lines.sort(key=lambda l: l['y_avg'])
        
        for i, line in enumerate(lines):
            line['line_id'] = i
        
        return lines
    
    def generate_line_combinations(self, line):
        boxes_sorted = sorted(line['boxes'], key=lambda b: b['bbox'][0])

        n = len(boxes_sorted)
        combinations = []

        for i in range(n):
            for j in range(i + 1, n + 1):
                selected_boxes = boxes_sorted[i:j]
                merged_text = ' '.join(b['text'] for b in selected_boxes)

                bboxes = [b['bbox'] for b in selected_boxes]
                merged_bbox = [
                    min(b[0] for b in bboxes),  # x_min
                    min(b[1] for b in bboxes),  # y_min
                    max(b[2] for b in bboxes),  # x_max
                    max(b[3] for b in bboxes)   # y_max
                ]
                
                center_x = (merged_bbox[0] + merged_bbox[2]) / 2
                center_y = (merged_bbox[1] + merged_bbox[3]) / 2
                
                combinations.append({
                    'boxes': selected_boxes,
                    'merged_text': merged_text,
                    'bbox': merged_bbox,
                    'center': (center_x, center_y),
                    'start_idx': i,
                    'end_idx': j - 1
                })
        
        return combinations
    
    def generate_candidate_one_line(
            self,
            lines,
            pred_value: str,
            point_x,
            point_y,
            max_distance
        ):
        """Generate candidates from single lines only."""
        all_candidates = []
        for line in lines:
            if len(line['boxes']) == 1:
                ocr_item_data = line['boxes'][0]
                rec_text = ocr_item_data['text']
                rec_bbox = ocr_item_data['bbox']

                # Calculate similarity
                similarity = (fuzz.ratio(pred_value, rec_text)) / 100.0

                # Calculate distance
                center_x = (rec_bbox[0] + rec_bbox[2]) / 2
                center_y = (rec_bbox[1] + rec_bbox[3]) / 2
                raw_distance = ((center_x - point_x)**2 + (center_y - point_y)**2)**0.5
                normalized_distance = 1.0 - (raw_distance / max_distance)

                score = self.distance_weight * normalized_distance + self.similarity_weight * similarity

                all_candidates.append({
                    'line_id': line['line_id'],
                    'line_y_avg': line['y_avg'],
                    'boxes': [ocr_item_data],
                    'merged_text': rec_text,
                    'bbox': rec_bbox,
                    'similarity': similarity,
                    'distance': normalized_distance,
                    'start_idx': 0,
                    'end_idx': 0,
                    'score': score
                })

            else:
                line_combinations = self.generate_line_combinations(line)

                for comb in line_combinations:
                    similarity = (fuzz.ratio(comb['merged_text'], pred_value)) / 100.0
                    raw_distance = ((comb['center'][0] - point_x)**2 + (comb['center'][1] - point_y)**2)**0.5
                    normalized_distance = 1.0 - (raw_distance / max_distance)

                    score = self.distance_weight * normalized_distance + self.similarity_weight * similarity

                    all_candidates.append({
                        'line_id': line['line_id'],
                        'line_y_avg': line['y_avg'],
                        'boxes': comb['boxes'],
                        'merged_text': comb['merged_text'],
                        'bbox': comb['bbox'],
                        'similarity': similarity,
                        'distance': normalized_distance,
                        'start_idx': comb['start_idx'],
                        'end_idx': comb['end_idx'],
                        'score': score
                    })
        return all_candidates

    def generate_candidate_multiple_lines(
        self,
        lines,
        pred_value: str,
        point_x,
        point_y,
        max_distance
    ):
        """Generate candidates that can span multiple adjacent lines."""
        all_candidates = []

        # Need at least 2 lines to combine
        if len(lines) < 2:
            return all_candidates

        added_single_lines = set()

        for i in range(len(lines) - 1):
            current_line = lines[i]
            next_line = lines[i + 1]

            current_line_combinations = self.generate_line_combinations(current_line)
            next_line_combinations = self.generate_line_combinations(next_line)

            # Add single-line candidates for current_line (if not already added)
            if current_line['line_id'] not in added_single_lines:
                for comb in current_line_combinations:
                    similarity = (fuzz.ratio(comb['merged_text'], pred_value)) / 100.0
                    raw_distance = ((comb['center'][0] - point_x)**2 + (comb['center'][1] - point_y)**2)**0.5
                    normalized_distance = 1.0 - (raw_distance / max_distance)
                    score = self.distance_weight * normalized_distance + self.similarity_weight * similarity

                    all_candidates.append({
                        'line_id': current_line['line_id'],
                        'line_y_avg': current_line['y_avg'],
                        'boxes': comb['boxes'],
                        'merged_text': comb['merged_text'],
                        'bbox': comb['bbox'],
                        'similarity': similarity,
                        'distance': normalized_distance,
                        'start_idx': comb['start_idx'],
                        'end_idx': comb['end_idx'],
                        'score': score
                    })
                added_single_lines.add(current_line['line_id'])

            # Add single-line candidates for next_line (if not already added)
            if next_line['line_id'] not in added_single_lines:
                for comb in next_line_combinations:
                    similarity = (fuzz.ratio(comb['merged_text'], pred_value)) / 100.0
                    raw_distance = ((comb['center'][0] - point_x)**2 + (comb['center'][1] - point_y)**2)**0.5
                    normalized_distance = 1.0 - (raw_distance / max_distance)
                    score = self.distance_weight * normalized_distance + self.similarity_weight * similarity

                    all_candidates.append({
                        'line_id': next_line['line_id'],
                        'line_y_avg': next_line['y_avg'],
                        'boxes': comb['boxes'],
                        'merged_text': comb['merged_text'],
                        'bbox': comb['bbox'],
                        'similarity': similarity,
                        'distance': normalized_distance,
                        'start_idx': comb['start_idx'],
                        'end_idx': comb['end_idx'],
                        'score': score
                    })
                added_single_lines.add(next_line['line_id'])

            # Generate all combinations of current line and next line (multi-line candidates)
            for curr_comb in current_line_combinations:
                for next_comb in next_line_combinations:
                    # Merge text (current line first, then next line)
                    merged_text = curr_comb['merged_text'] + ' ' + next_comb['merged_text']

                    # Merge bboxes
                    merged_bbox = [
                        min(curr_comb['bbox'][0], next_comb['bbox'][0]),  # x_min
                        min(curr_comb['bbox'][1], next_comb['bbox'][1]),  # y_min
                        max(curr_comb['bbox'][2], next_comb['bbox'][2]),  # x_max
                        max(curr_comb['bbox'][3], next_comb['bbox'][3])   # y_max
                    ]

                    # Calculate center
                    center_x = (merged_bbox[0] + merged_bbox[2]) / 2
                    center_y = (merged_bbox[1] + merged_bbox[3]) / 2

                    # Calculate similarity
                    similarity = (fuzz.ratio(merged_text, pred_value)) / 100.0

                    # Calculate distance
                    raw_distance = ((center_x - point_x)**2 + (center_y - point_y)**2)**0.5
                    normalized_distance = 1.0 - (raw_distance / max_distance)

                    # Score
                    score = self.distance_weight * normalized_distance + self.similarity_weight * similarity

                    # Combine boxes from both lines
                    combined_boxes = curr_comb['boxes'] + next_comb['boxes']

                    all_candidates.append({
                        'line_ids': [current_line['line_id'], next_line['line_id']],
                        'line_y_avgs': [current_line['y_avg'], next_line['y_avg']],
                        'boxes': combined_boxes,
                        'merged_text': merged_text,
                        'bbox': merged_bbox,
                        'similarity': similarity,
                        'distance': normalized_distance,
                        'start_idx': None,
                        'end_idx': None,
                        'score': score
                    })

        return all_candidates

    def find_best_matching_line_exhaustive(
        self,
        filtered_ocr_results: list,
        pred_point: list,
        pred_value: str,
        y_tolerance: int,
        enable_combine_multiple_lines: bool = False,
        image_size: tuple = None
    ):
        # Step 1: Group boxes
        lines = self.group_boxes_by_y_center(filtered_ocr_results, y_tolerance)
        if not lines:
            return None

        # Step 2: Generate all combinations
        all_candidates = []
        point_x, point_y = pred_point

        # Calculate max_distance from image size (diagonal)
        if image_size is not None:
            width, height = image_size
            # Convert numpy types to Python native and validate
            width = float(width) if hasattr(width, 'item') else float(width)
            height = float(height) if hasattr(height, 'item') else float(height)
        else:
            # Fallback to default A4 scan size if not provided
            width, height = 2481.0, 3509.0

        # Validate width and height to avoid math domain error
        if width <= 0 or height <= 0 or math.isnan(width) or math.isnan(height):
            logger.warning(f"Invalid image_size: width={width}, height={height}, using default A4 size")
            width, height = 2481.0, 3509.0

        max_distance = math.sqrt(width**2 + height**2)

        if not enable_combine_multiple_lines:
            all_candidates = self.generate_candidate_one_line(
                lines,
                pred_value,
                point_x,
                point_y,
                max_distance
            )
        else:
            all_candidates = self.generate_candidate_multiple_lines(
                lines,
                pred_value,
                point_x,
                point_y,
                max_distance
            )

        # Step 3: Return best candidate
        if not all_candidates:
            return None

        all_candidates = sorted(
            all_candidates,
            key=lambda x: x["score"],
            reverse=True
        )
        best_candidate = max(all_candidates, key=lambda x: x['score'])
        return best_candidate

    def map_bbox_for_single_value(
        self,
        value_data: dict,
        ocr_results: list,
        enable_combine_multiple_lines: bool = False,
        image_size: tuple = None
    ):
        pred_point = value_data['point']
        pred_text = value_data['value']

        normalized_value_text = self.normalize_text_to_fullwidth(pred_text)

        ocr_results = self.calculate_y_center(ocr_results)
        filtered_ocr_results = self.filtered_noise(normalized_value_text, ocr_results)

        best_candidate = self.find_best_matching_line_exhaustive(
            filtered_ocr_results=filtered_ocr_results,
            pred_point=pred_point,
            pred_value=normalized_value_text,
            y_tolerance=self.y_tolerance,
            enable_combine_multiple_lines=enable_combine_multiple_lines,
            image_size=image_size
        )

        return best_candidate
    
    def map_bbox_for_all_values(
        self,
        ocr_results: list,
        vlm_results: dict,
        image: np.ndarray = None
    ):
        """
        Map bbox for all values with automatic re-OCR refinement when needed.

        Args:
            ocr_results: List of OCR results with 'text' and 'bbox' keys
            vlm_results: Dict of VLM results with keys and value_data
            image: Original image (numpy array) for re-OCR. If provided, re-OCR
                   will be applied to any best_candidate that meets should_re_ocr criteria.
        """
        output_results = dict()

        # Get image size for distance normalization
        image_size = None
        if image is not None:
            # image shape is (height, width, channels) for color or (height, width) for grayscale
            height, width = image.shape[:2]
            image_size = (width, height)

        # Keys that need combine multiple lines
        multi_line_keys = [
            'RepresentativeArchitectOfficeName',
            'ConstructionSupervisorArchitectOfficeName',
            'ConstructionWorkerOfficeName'
        ]

        for key, value_item in vlm_results.items():
            if value_item is None or not isinstance(value_item, dict):
                continue
            if value_item.get('value') is None or isinstance(value_item.get('value'), bool):
                continue

            enable_combine_multiple_lines = key in multi_line_keys

            # Step 1: Get best candidate
            best_candidate = self.map_bbox_for_single_value(
                value_item,
                ocr_results,
                enable_combine_multiple_lines=enable_combine_multiple_lines,
                image_size=image_size
            )

            # Step 2: Check and apply re-OCR if needed (for ALL keys)
            if best_candidate is not None and image is not None:
                target_value = value_item.get('value', '')
                merged_text = best_candidate.get('merged_text', '')
                original_bbox = best_candidate.get('bbox', [])

                if self.should_re_ocr(target_value, merged_text):
                    logger.info(f"Applying re-OCR for key: {key}")

                    # Perform re-OCR
                    re_ocr_output = self.re_ocr(image, original_bbox)

                    if re_ocr_output['texts']:
                        # Transform and map
                        re_ocr_results = self._transform_ocr_output(re_ocr_output)

                        # Create value_data with center point relative to crop
                        center_x = (original_bbox[0] + original_bbox[2]) // 2
                        center_y = (original_bbox[1] + original_bbox[3]) // 2

                        re_ocr_value_data = {
                            'point': [center_x - original_bbox[0], center_y - original_bbox[1]],
                            'value': target_value
                        }

                        # Calculate crop image size for re-OCR
                        try:
                            crop_width = float(original_bbox[2]) - float(original_bbox[0])
                            crop_height = float(original_bbox[3]) - float(original_bbox[1])
                        except (ValueError, TypeError):
                            logger.warning(f"Invalid bbox values: {original_bbox}, skipping re-OCR")
                            continue
                        # Ensure valid dimensions for math.sqrt
                        if crop_width <= 0 or crop_height <= 0 or math.isnan(crop_width) or math.isnan(crop_height):
                            logger.warning(f"Invalid crop size: {crop_width}x{crop_height}, skipping re-OCR")
                            continue
                        crop_image_size = (crop_width, crop_height)

                        refined_candidate = self.map_bbox_for_single_value(
                            value_data=re_ocr_value_data,
                            ocr_results=re_ocr_results,
                            enable_combine_multiple_lines=True,
                            image_size=crop_image_size
                        )

                        if refined_candidate is not None:
                            # Convert to absolute bbox
                            relative_bbox = refined_candidate['bbox']
                            absolute_bbox = self._convert_to_absolute_bbox(relative_bbox, original_bbox)

                            refined_candidate['bbox'] = absolute_bbox
                            refined_candidate['re_ocr_applied'] = True
                            refined_candidate['original_bbox'] = original_bbox

                            best_candidate = refined_candidate
                            logger.info(f"Re-OCR successful for {key}, similarity: {refined_candidate.get('similarity', 0):.2f}")

            output_results[key] = {
                'merged_text': best_candidate['merged_text'] if best_candidate else None,
                'vlm_value': value_item['value'],  # Original VLM extraction result
                'bbox': best_candidate['bbox'] if best_candidate else None,
                'point': value_item['point'],
                're_ocr_applied': best_candidate.get('re_ocr_applied', False) if best_candidate else False
            }

        return output_results
    
    def normalize_map_bbox_output_results(
        self,
        output_results: dict,
        key_list: list,
        enabled_debug: bool = False
    ):
        formatted_output_results = dict()

        # Initialize all keys from key_list with None values
        for key in key_list:
            formatted_output_results[key] = {
                'value': None,
                'bbox': None
            }

        # Fill in actual values from output_results
        for key, value_item in output_results.items():
            if key in key_list:
                formatted_output_results[key] = {
                    'value': value_item.get('vlm_value'),  # Use VLM value instead of OCR merged_text
                    'bbox': value_item.get('bbox'),
                    'point': value_item.get('point')
                }


        return formatted_output_results
    
    
    def visualize_single_key(
        self,
        image: np.ndarray,
        key: str,
        point: tuple,
        bbox: list
    ) -> np.ndarray:
        """
        Visualize a single key-value pair on the image.

        Args:
            image: Input image (will be modified in place)
            key: Field name/key
            point: VLM predicted point (x, y)
            bbox: Bounding box [x_min, y_min, x_max, y_max]

        Returns:
            Modified image
        """
        overlay = image.copy()
        x_min, y_min, x_max, y_max = int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])

        # Draw filled rectangle with transparency
        cv2.rectangle(overlay, (x_min, y_min), (x_max, y_max), (157, 177, 142), -1)
        cv2.addWeighted(overlay, 0.3, image, 0.7, 0, image)

        # Draw border
        cv2.rectangle(image, (x_min, y_min), (x_max, y_max), (157, 177, 142), 2)

        # Draw label background and text
        label = f"{key}"
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.5
        thickness = 1
        (tw, th), _ = cv2.getTextSize(label, font, font_scale, thickness)

        # Label background
        cv2.rectangle(image, (x_min, y_min - th - 8),
                     (x_min + tw + 6, y_min - 2), (253, 128, 131), -1)

        # Label text
        cv2.putText(image, label, (x_min + 3, y_min - 5),
                   font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)

        # Draw VLM point
        if point is not None:
            cv2.circle(image, (int(point[0]), int(point[1])), 5, (255, 0, 0), -1)

        return image

    def visualize_all_results(
        self,
        output_results: dict,
        image: np.ndarray
    ) -> np.ndarray:
        """
        Visualize all mapped results on the image.

        Args:
            output_results: Dict with keys and their mapped values/bboxes
            image: Input image

        Returns:
            Image with all visualizations
        """
        vis_image = image.copy()

        for key, value_item in output_results.items():
            if value_item is None:
                continue

            bbox = value_item.get('bbox')
            point = value_item.get('point')

            # Skip if bbox is None
            if bbox is None:
                logger.debug(f"Skipping visualization for {key}: bbox is None")
                continue

            vis_image = self.visualize_single_key(vis_image, key, point, bbox)

        return vis_image

    def _convert_to_serializable(self, obj):
        """Convert numpy types to Python native types for JSON serialization."""
        if isinstance(obj, dict):
            return {k: self._convert_to_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._convert_to_serializable(item) for item in obj]
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, (np.int8, np.int16, np.int32, np.int64)):
            return int(obj)
        elif isinstance(obj, (np.float16, np.float32, np.float64)):
            return float(obj)
        elif isinstance(obj, np.bool_):
            return bool(obj)
        return obj

    def save_and_visualization(
        self,
        output_results: dict,
        image: np.ndarray,
        debug_config: dict,
        raw_ocr_words: list,
        raw_kie_results: dict,
        image_name: str = "result",
    ) -> None:
        """
        Save visualization image and JSON results to debug folder.

        Args:
            output_results: Dict with mapped results
            image: Input image
            debug_config: Debug configuration dict
            raw_ocr_words: Raw OCR words list from OCR step
            raw_kie_results: Raw KIE results dict from KIE step
            image_name: Name of the image for file naming
        """
        if not output_results:
            logger.debug("No result to save")
            return

        folder_path = debug_config.get("folder_path", "./debug")
        date_format = debug_config.get("date_format", "%d-%m-%Y")
        date_str = datetime.now().strftime(date_format)
        save_folder_path = os.path.join(folder_path, date_str, "MAP_BBOX", image_name)
        os.makedirs(save_folder_path, exist_ok=True)

        # Save visualization image
        vis_image = self.visualize_all_results(output_results, image)
        vis_output_path = os.path.join(save_folder_path, f"{image_name}_visualize.jpg")
        cv2.imwrite(vis_output_path, vis_image)
        logger.debug(f"Saved MAP_BBOX visualization: {vis_output_path}")

        # Save JSON results (convert numpy types to Python native types)
        json_output_path = os.path.join(save_folder_path, f"{image_name}_bbox.json")
        serializable_results = self._convert_to_serializable(output_results)
        with open(json_output_path, 'w', encoding='utf-8') as f:
            json.dump(serializable_results, f, ensure_ascii=False, indent=2)
        logger.debug(f"Saved MAP_BBOX debug output: {json_output_path}")

        # Save raw OCR words JSON
        if raw_ocr_words is not None:
            ocr_json_path = os.path.join(save_folder_path, f"{image_name}_raw_ocr_words.json")
            serializable_ocr = self._convert_to_serializable(raw_ocr_words)
            with open(ocr_json_path, 'w', encoding='utf-8') as f:
                json.dump(serializable_ocr, f, ensure_ascii=False, indent=2)
            logger.debug(f"Saved raw OCR words: {ocr_json_path}")

        # Save raw KIE results JSON
        if raw_kie_results is not None:
            kie_json_path = os.path.join(save_folder_path, f"{image_name}_raw_kie_results.json")
            serializable_kie = self._convert_to_serializable(raw_kie_results)
            with open(kie_json_path, 'w', encoding='utf-8') as f:
                json.dump(serializable_kie, f, ensure_ascii=False, indent=2)
            logger.debug(f"Saved raw KIE results: {kie_json_path}")

    # ==================== RE-OCR PIPELINE METHODS ====================

    def _init_ocr_engine(self):
        """
        Lazy initialization of PaddleOCR engine.
        Only initializes once and reuses the same instance.
        """
        if not hasattr(self, '_ocr_engine') or self._ocr_engine is None:
            if PaddleOCR is None:
                raise ImportError("PaddleOCR is not installed. Please install it with: pip install paddleocr")

            self._ocr_engine = PaddleOCR(
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                return_word_box=True
            )
            logger.info("PaddleOCR engine initialized for re-OCR")

        return self._ocr_engine

    def should_re_ocr(
        self,
        target_value: str,
        merged_text: str,
        extra_chars_threshold: int = 5,
        partial_ratio_threshold: float = 70.0
    ) -> bool:
        """
        Check if re-OCR is needed based on text comparison.

        Args:
            target_value: The target value from KIE result
            merged_text: The merged text from best candidate
            extra_chars_threshold: Minimum extra characters in merged_text (default: 5)
            partial_ratio_threshold: Minimum partial ratio for substring match (default: 70.0)

        Returns:
            True if re-OCR is needed, False otherwise
        """
        if not target_value or not merged_text:
            return False

        # Condition 1: merged_text must be longer than target_value by threshold
        extra_chars = len(merged_text) - len(target_value)

        # Condition 2: target_value should be a substring of merged_text
        partial_ratio = fuzz.partial_ratio(target_value, merged_text)

        should_reocr = (partial_ratio >= partial_ratio_threshold) and (extra_chars >= extra_chars_threshold)

        if should_reocr:
            logger.debug(f"Re-OCR needed: extra_chars={extra_chars}, partial_ratio={partial_ratio:.2f}")

        return should_reocr

    def re_ocr(
        self,
        image: np.ndarray,
        bbox: list
    ) -> dict:
        """
        Perform OCR on a cropped region of the image.

        Args:
            image: Original image (numpy array)
            bbox: Bounding box [x1, y1, x2, y2] to crop

        Returns:
            Dict with 'texts' and 'bboxes' from OCR results
        """
        x1, y1, x2, y2 = [int(coord) for coord in bbox]
        crop_image = image[y1:y2, x1:x2]

        if crop_image.size == 0:
            logger.warning(f"Empty crop image for bbox: {bbox}")
            return {'texts': [], 'bboxes': []}

        ocr_engine = self._init_ocr_engine()
        ocr_results = ocr_engine.predict(crop_image)

        # ocr.predict() returns list, get first element
        result = ocr_results[0] if ocr_results else {}

        output_results = {
            'texts': result.get('rec_texts', []),
            'bboxes': result.get('rec_boxes', [])
        }

        logger.debug(f"Re-OCR found {len(output_results['texts'])} text regions")
        return output_results

    def _transform_ocr_output(self, ocr_output: dict) -> list:
        """
        Transform re_ocr output to exhaustive_mapper format.

        Args:
            ocr_output: Dict with 'texts' and 'bboxes' from re_ocr

        Returns:
            List of dicts with 'text' and 'bbox' keys
        """
        results = []
        for text, bbox in zip(ocr_output['texts'], ocr_output['bboxes']):
            results.append({
                'text': text,
                'bbox': bbox.tolist() if hasattr(bbox, 'tolist') else list(bbox)
            })
        return results

    @staticmethod
    def _convert_to_absolute_bbox(relative_bbox: list, original_bbox: list) -> list:
        """
        Convert relative bbox (from cropped image) to absolute bbox (on original image).

        Args:
            relative_bbox: [x1, y1, x2, y2] - bbox on cropped image
            original_bbox: [x1, y1, x2, y2] - bbox used to crop original image

        Returns:
            absolute_bbox: [x1, y1, x2, y2] - bbox on original image
        """
        x_offset = original_bbox[0]
        y_offset = original_bbox[1]

        return [
            relative_bbox[0] + x_offset,
            relative_bbox[1] + y_offset,
            relative_bbox[2] + x_offset,
            relative_bbox[3] + y_offset
        ]

