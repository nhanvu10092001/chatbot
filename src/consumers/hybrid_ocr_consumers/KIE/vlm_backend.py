"""
VLM (Vision Language Model) Backend implementation for KIE
"""
import base64
import json
import logging
import os
import time
from datetime import datetime
from typing import Any, Dict, Optional, Tuple, Union

import cv2
import numpy as np
from openai import OpenAI

from .kie_backend import KIEBackend
from .schema import build_response_format
from .exceptions import (
    KIEInitializationError,
    KIEExtractionError,
    KIEImageEncodingError
)

logger = logging.getLogger(__name__)


class VLMBackend(KIEBackend):
    """VLM-based Key Information Extraction backend using OpenAI API"""

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize VLM backend

        Args:
            config: Configuration dict with keys:
                - api_key: OpenAI API key
                - model_name: Model to use (default: gpt-4o)
                - input_price: Price per 1M input tokens (default: 0.0)
                - output_price: Price per 1M output tokens (default: 0.0)
        """
        super().__init__(config, name="vlm")
        self.api_key = config.get("api_key") 
        self.model_name = config.get("model_name", "gpt-4o")
        self.input_price = config.get("input_price", 0.0)
        self.output_price = config.get("output_price", 0.0)
        self.client: Optional[OpenAI] = None

    def initialize(self) -> None:
        """Initialize the OpenAI client"""
        if self.initialized:
            return

        # if not self.api_key:
        #     raise KIEInitializationError("API key is required for VLM backend")

        try:
            self.client = OpenAI(api_key=self.api_key)
            self.initialized = True
            logger.info(f"VLM ({self.model_name}) initialized successfully")
        except Exception as e:
            if os.getenv("OPENAI_API_KEY") is not None:
                self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
                self.initialized = True
                logger.info(f"VLM ({self.model_name}) initialized successfully")
            else:   
                self.initialized = False
                logger.error(f"Failed to initialize VLM: {e}")
                raise KIEInitializationError(f"Failed to initialize VLM: {e}") from e

    def _encode_image_to_base64(self, image: Union[np.ndarray, str]) -> str:
        """
        Convert image to base64 string

        Args:
            image: numpy array or file path

        Returns:
            Base64 encoded string

        Raises:
            KIEImageEncodingError: If encoding fails
        """
        try:
            if isinstance(image, np.ndarray):
                success, buffer = cv2.imencode('.jpg', image)
                if not success:
                    raise KIEImageEncodingError("Failed to encode numpy array to JPEG")
                return base64.b64encode(buffer).decode('utf-8')

            elif isinstance(image, str):
                if os.path.isfile(image):
                    with open(image, "rb") as f:
                        return base64.b64encode(f.read()).decode('utf-8')
                return image

            else:
                raise KIEImageEncodingError(f"Unsupported image type: {type(image)}")

        except KIEImageEncodingError:
            raise
        except Exception as e:
            raise KIEImageEncodingError(f"Failed to encode image: {e}") from e

    def _calculate_cost(self, usage) -> Tuple[float, float, float]:
        """
        Calculate API usage cost

        Args:
            usage: OpenAI usage object

        Returns:
            Tuple of (input_cost, output_cost, total_cost)
        """
        input_cost = usage.prompt_tokens * (self.input_price / 1_000_000)
        output_cost = usage.completion_tokens * (self.output_price / 1_000_000)
        return input_cost, output_cost, input_cost + output_cost

    def _validate_inputs(
        self,
        image: np.ndarray,
        prompt: str,
        schema: Dict[str, Any]
    ) -> None:
        """Validate extraction inputs"""
        if image is None:
            raise ValueError("Image cannot be None")
        if not isinstance(image, np.ndarray):
            raise ValueError(f"Image must be numpy array, got {type(image)}")
        if not prompt or not prompt.strip():
            raise ValueError("Prompt cannot be empty")
        if not schema:
            raise ValueError("Schema cannot be empty")

    def extract_with_schema(
        self,
        image: np.ndarray,
        prompt: str,
        schema: Dict[str, Any],
        schema_name: str = "extraction_schema",
        strict: bool = False
    ) -> Dict[str, Any]:
        """
        Extract key-value pairs from image using schema

        Args:
            image: Input image as numpy array
            prompt: Extraction prompt
            schema: JSON schema for structured output
            schema_name: Name of the schema
            strict: Whether to enforce strict schema validation
            enable_debug: Whether to save debug output
            debug_folder_path: Path to debug folder
            image_name: Name of the image for debug file naming

        Returns:
            Dict containing:
                - result: Extracted data
                - usage: Token usage info
                - cost: Cost breakdown
                - processing_time: Time taken

        Raises:
            KIEExtractionError: If extraction fails
        """
        self._validate_inputs(image, prompt, schema)

        if not self.initialized:
            self.initialize()

        try:
            base64_image = self._encode_image_to_base64(image)

            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}
                            }
                        ]
                    }
                ],
                response_format=build_response_format(schema, schema_name, strict),
                temperature=0.1,
                seed=18
            )

            response_content = response.choices[0].message.content
            try:
                raw_VLM_result_dict = json.loads(response_content)
            except json.JSONDecodeError:
                logger.warning("Failed to parse JSON response, returning raw content")
                raw_VLM_result_dict = {"raw_response": response_content}

            usage = response.usage
            input_cost, output_cost, total_cost = self._calculate_cost(usage)

            return {
                "result": raw_VLM_result_dict,
                "usage": {
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "total_tokens": usage.total_tokens
                },
                "cost": {
                    "input_cost": input_cost,
                    "output_cost": output_cost,
                    "total_cost": total_cost
                }
            }

        except KIEImageEncodingError:
            raise
        except Exception as e:
            logger.error(f"Extraction failed: {e}")
            raise KIEExtractionError(f"Failed to extract from image: {e}") from e

    def normalize_output_result(
        self,
        raw_VLM_extraction_result: Dict[str, Any],
        field_mapping: Dict[tuple, str],
        debug_config: Dict[str, Any] = None,
        image_name: str = 'image'
    ) -> Dict[str, Any]:
        """
        Normalize extraction result to standard format

        Args:
            extraction_result: Raw extraction result from extract_with_schema
            field_mapping: Mapping from (section, field) tuple to output key

        Returns:
            Normalized key-value dict
        """
        if not raw_VLM_extraction_result:
            logger.warning("Empty or invalid extraction result")
            return {}

        formatted_result = {}

        for section, fields in raw_VLM_extraction_result.items():
            if not isinstance(fields, dict):
                continue

            for field, field_data in fields.items():
                key = (section, field)
                if key in field_mapping:
                    new_key = field_mapping[key]
                    if isinstance(field_data, dict):
                        formatted_result[new_key] = {
                            'value': field_data.get("value"),
                            'point': field_data.get("point")
                        }
                    else:
                        formatted_result[new_key] = field_data

        # Visualize format result
        if debug_config and debug_config.get("enabled", False):
            self.save_debug_and_visualization(
                result = formatted_result,
                debug_config = debug_config or {},
                image_name = image_name
            )

        return formatted_result

    def save_debug_and_visualization(
        self,
        result: Dict[str, Any],
        debug_config: Dict[str, Any],
        image_name: str
    ) -> None:
        """
        Save extraction result to debug folder

        Args:
            result: Extraction result to save
            debug_folder_path: Path to debug folder
            image_name: Name of the image for file naming
        """
        if not result:
            logger.debug("No result to save")
            return

        folder_path = debug_config.get("folder_path", "./debug")
        date_format = debug_config.get("date_format", "%d-%m-%Y")
        date_str = datetime.now().strftime(date_format)
        save_folder_path = os.path.join(folder_path, date_str, "KIE_VLM")
        os.makedirs(save_folder_path, exist_ok=True)

        json_path = os.path.join(save_folder_path, f"{image_name}.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        logger.debug(f"Saved VLM debug output: {json_path}")
