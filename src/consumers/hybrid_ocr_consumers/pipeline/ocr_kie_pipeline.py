"""
OCR + KIE Pipeline
Combines OCR text detection with VLM-based key information extraction
"""
from typing import Any, Dict, List

import numpy as np

from .base_pipeline import BasePipeline
from OCR import OCRFactory
from KIE import KIEFactory
from KIE.schema import build_dynamic_schema
from MAP_BBOX import BBoxMapperFactory
from logs import logger


class OCRKIEPipeline(BasePipeline):
    """Pipeline that runs OCR followed by KIE extraction"""

    def __init__(
        self,
        ocr_config: Dict[str, Any] = None,
        kie_config: Dict[str, Any] = None,
        bbox_mapper_config: Dict[str, Any] = None,
        prompt: str = None,
        schema: Dict[str, Any] = None,
        field_mapping: Dict[tuple, str] = None,
        debug_config: Dict[str, Any] = None
    ):
        """
        Initialize OCR + KIE Pipeline

        Args:
            ocr_config: Configuration for OCR backend
            kie_config: Configuration for KIE backend (must include api_key)
            bbox_mapper_config: Configuration for BBox mapper backend
            prompt: Extraction prompt for KIE
            schema: JSON schema for structured extraction
            field_mapping: Mapping from (section, field) tuple to output key
            debug_config: Debug configuration dict with enabled, folder_path, date_format
        """
        super().__init__(name="OCR_KIE_Pipeline", debug=bool(debug_config and debug_config.get("enabled", False)))

        self.ocr_config = ocr_config or {}
        self.kie_config = kie_config or {}
        self.bbox_mapper_config = bbox_mapper_config or {}
        self.prompt = prompt
        self.schema = schema
        self.field_mapping = field_mapping or {}
        self.debug_config = debug_config or {}
        self.debug_folder_path = self.debug_config.get("folder_path")
        # Initialize backends
        self.ocr_backend = None
        self.kie_backend = None
        self.bbox_mapper_backend = None

        self._setup_pipeline()

    @staticmethod
    def _validate_extract_fields(extract_fields: Dict[str, Any]) -> None:
        """
        Validate extract_fields structure when provided.
        Expected format:
            {
                "field_name": {"description": "..."},
                ...
            }
        Raises ValueError if structure is invalid.
        """
        if not isinstance(extract_fields, dict):
            raise ValueError(f"extract_fields must be a dict, got {type(extract_fields).__name__}")
        for field_name, field_info in extract_fields.items():
            if not isinstance(field_name, str) or not field_name.strip():
                raise ValueError(f"extract_fields keys must be non-empty strings, got: {field_name!r}")
            if not isinstance(field_info, dict):
                raise ValueError(
                    f"extract_fields['{field_name}'] must be a dict, got {type(field_info).__name__}"
                )
            if "description" not in field_info:
                raise ValueError(
                    f"extract_fields['{field_name}'] is missing required key 'description'"
                )

    def _setup_pipeline(self):
        """Setup pipeline steps"""
        # Step 1: OCR
        self.add_step(
            name="OCR",
            process_func=self._run_ocr,
            required_inputs=["image", "image_name"],
            output_keys=["ocr_words", "ocr_confidence", "ocr_timing"]
        )

        # Step 2: KIE
        self.add_step(
            name="KIE",
            process_func=self._run_kie,
            required_inputs=["image", "image_name", "extract_fields", "prompt"],
            output_keys=["kie_result", "kie_raw_result", "kie_usage", "kie_cost"]
        )

        # Step 3: MAP_BBOX
        self.add_step(
            name="MAP_BBOX",
            process_func=self._run_bbox_mapping,
            required_inputs=["image", "image_name", "ocr_words", "kie_result", "extract_fields"],
            output_keys=["bbox_mapping_result"]
        )

    def _init_backends(self):
        """Lazy initialization of backends"""
        if self.ocr_backend is None:
            self.ocr_backend = OCRFactory.create_backend("paddleocr", config=self.ocr_config)

        if self.kie_backend is None:
            self.kie_backend = KIEFactory.create_backend("vlm", config=self.kie_config.get("vlm", {}))

        if self.bbox_mapper_backend is None:
            self.bbox_mapper_backend = BBoxMapperFactory.create_backend(
                "exhaustive", config=self.bbox_mapper_config
            )

    def _run_ocr(self, image: np.ndarray, image_name: str = "image") -> Dict[str, Any]:
        """
        Run OCR step

        PaddleOCRBackend.detect_and_recognize returns:
            - words: List[Dict] với format {"text", "bbox", "confidence"}
            - avg_confidence: float
            - timing_info: Dict[str, float]
        """
        self._init_backends()

        words, avg_confidence, timing_info = self.ocr_backend.detect_and_recognize(
            image,
            image_name=image_name,
            enable_debug=self.debug
        )

        return {
            "ocr_words": words,
            "ocr_confidence": avg_confidence,
            "ocr_timing": timing_info
        }

    def _run_kie(self, image: np.ndarray, image_name: str = "image", extract_fields: Dict[str, Any] = None, prompt: str = None) -> Dict[str, Any]:
        """
        Run KIE step

        - extract_fields=None: dùng self.prompt + self.schema cố định.
        - extract_fields có data: TODO — dynamic KIE.
        """
        self._init_backends()

        if extract_fields:
            img_h, img_w = image.shape[:2]
            dynamic_schema = build_dynamic_schema(extract_fields)
            field_lines = "\n".join(
                ["Extract the following fields from the document image:"]
                + [f"- {name}: {info.get('description', '')}" for name, info in extract_fields.items()]
                + [f"\nFor each field, return the value and center point [x, y] where it appears. Image size: {img_w} (width) x {img_h} (height). Return null if not found."]
            )
            dynamic_prompt = f"{prompt}\n{field_lines}" if prompt else field_lines
            result = self.kie_backend.extract_with_schema(
                image=image,
                prompt=dynamic_prompt,
                schema=dynamic_schema,
                schema_name="dynamic_extraction_schema",
                strict=False
            )
            # Output đã flat: {field_name: {"value": ..., "point": ...}}
            formatted_result = {
                k: {"value": v.get("value") if isinstance(v, dict) else v,
                    "point": v.get("point") if isinstance(v, dict) else None}
                for k, v in result["result"].items()
            }
            return {
                "kie_result": formatted_result,
                "kie_raw_result": result["result"],
                "kie_usage": result["usage"],
                "kie_cost": result["cost"]
            }

        if prompt:
            logger.warning(
                "prompt is provided but extract_fields is empty — prompt will be ignored, "
                "falling back to static Construction Document schema."
            )

        if not self.prompt or not self.schema:
            raise ValueError("Prompt and schema are required for KIE extraction")

        # Extract with schema using VLM backend
        result = self.kie_backend.extract_with_schema(
            image=image,
            prompt=self.prompt,
            schema=self.schema,
            schema_name="extraction_schema",
            strict=False
        )

        # Normalize output result using field mapping
        formatted_result = self.kie_backend.normalize_output_result(
            raw_VLM_extraction_result=result["result"],
            field_mapping=self.field_mapping,
            debug_config=self.debug_config,
            image_name=image_name
        )

        return {
            "kie_result": formatted_result,
            "kie_raw_result": result["result"],
            "kie_usage": result["usage"],
            "kie_cost": result["cost"]
        }

    def _run_bbox_mapping(
        self,
        image: np.ndarray,
        image_name: str,
        ocr_words: List[Dict[str, Any]],
        kie_result: Dict[str, Any],
        extract_fields: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        Run BBox mapping step

        ExhaustiveMapperBackend.map_bbox_for_all_values expects:
            - ocr_results: List[Dict] với format {"text", "bbox", "confidence"}
            - vlm_results: Dict với format {key: {"value", "point"}}

        ExhaustiveMapperBackend.normalize_map_bbox_output_results returns:
            - Dict với format {key: {"value", "bbox"}}
        """
        self._init_backends()

        # Map all KIE values to bounding boxes using exhaustive mapper
        # ocr_words already has format {"text", "bbox", "confidence"} from OCR step
        # Pass image to enable re-OCR refinement when needed
        output_results = self.bbox_mapper_backend.map_bbox_for_all_values(
            ocr_results=ocr_words,
            vlm_results=kie_result,
            image=image
        )

        # Normalize output with all expected keys
        key_list = list(extract_fields.keys()) if extract_fields else list(self.field_mapping.values())
        normalized_results = self.bbox_mapper_backend.normalize_map_bbox_output_results(
            output_results=output_results,
            key_list=key_list,
            enabled_debug=self.debug
        )

        # Save debug if enabled
        if self.debug and self.debug_folder_path:
            self.bbox_mapper_backend.save_and_visualization(
                output_results=normalized_results,
                image=image,
                debug_config=self.debug_config,
                image_name=image_name,
                raw_ocr_words=ocr_words,
                raw_kie_results=kie_result
            )

        return {
            "bbox_mapping_result": normalized_results
        }

    def _build_output(self) -> Dict[str, Any]:
        """Build final output from context"""
        return {
            "ocr": {
                "words": self.context.get("ocr_words", []),
                "confidence": self.context.get("ocr_confidence", 0.0),
                "timing": self.context.get("ocr_timing", {})
            },
            "kie": {
                "result": self.context.get("kie_result", {}),
                "raw_result": self.context.get("kie_raw_result", {}),
                "usage": self.context.get("kie_usage", {}),
                "cost": self.context.get("kie_cost", {})
            },
            "bbox_mapping": self.context.get("bbox_mapping_result", {}),
            "timing": self.timing
        }

    def run(
        self,
        image: np.ndarray,
        image_name: str = "image",
        extract_fields: Dict[str, Any] = None,
        prompt: str = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Run the OCR + KIE pipeline

        Args:
            image: Input image as numpy array
            image_name: Name of the image for debugging
            extract_fields: Optional dict of fields to extract dynamically.
                If None, uses the pre-configured schema and prompt.
            **kwargs: Additional context

        Returns:
            Dict with ocr, kie and bbox_mapping results
        """
        if extract_fields:
            self._validate_extract_fields(extract_fields)
        return super().run(image, image_name=image_name, extract_fields=extract_fields, prompt=prompt, **kwargs)
