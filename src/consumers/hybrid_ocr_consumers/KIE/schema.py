"""
Schema definition for Japanese construction permit extraction
"""
from typing import Any, Dict, List, Optional


def create_field_with_point(
    field_type: str = "string",
    pattern: Optional[str] = None,
    enum: Optional[List[str]] = None,
    description: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a schema field with optional point location

    Args:
        field_type: JSON type of the value (string, number, etc.)
        pattern: Regex pattern for validation
        enum: List of allowed values
        description: Field description

    Returns:
        JSON schema object with value and point properties
    """
    if enum:
        value_schema = {"anyOf": [{"type": field_type, "enum": enum}, {"type": "null"}]}
    else:
        value_schema = {"anyOf": [{"type": field_type}, {"type": "null"}]}
        if pattern:
            value_schema["anyOf"][0]["pattern"] = pattern

    if description:
        value_schema["description"] = description

    return {
        "type": "object",
        "properties": {
            "value": value_schema,
            "point": {
                "anyOf": [
                    {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 2,
                        "maxItems": 2,
                        "description": "Center point [x, y] where this value appears. Image size: 2481 (width) x 3509 (height)"
                    },
                    {"type": "null"}
                ]
            }
        },
        "required": ["value"]
    }


def build_dynamic_schema(extract_fields: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build a flat JSON schema from extract_fields dict.

    Args:
        extract_fields: Dict with format {field_name: {"description": "..."}}

    Returns:
        Flat JSON schema (no nested sections) compatible with OpenAI structured output
    """
    return {
        "type": "object",
        "properties": {
            field_name: create_field_with_point(
                "string",
                description=field_info.get("description", "")
            )
            for field_name, field_info in extract_fields.items()
        },
        "required": [],
        "additionalProperties": False
    }


def build_response_format(
    schema: Dict[str, Any],
    schema_name: str = "extraction_schema",
    strict: bool = False
) -> Dict[str, Any]:
    """
    Build OpenAI-compatible response format for structured output

    Args:
        schema: JSON schema defining the expected structure
        schema_name: Name identifier for the schema
        strict: Whether to enforce strict schema validation

    Returns:
        Response format dict for OpenAI API
    """
    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema_name,
            "strict": strict,
            "schema": schema
        }
    }


JAPANESE_PERMIT_SCHEMA = {
    "type": "object",
    "properties": {
        # Section 1: Applicant (建築主)
        "Applicant": {
            "type": "object",
            "description": """
                Extract Applicant fields ONLY from section [1. 建築主] (may appear on the first page).
                Do NOT use any information from other sections or pages.
                If not explicitly present in [1. 建築主], return null.
            """,
            "properties": {
                "name": create_field_with_point("string"),
                "postal_code": create_field_with_point("string", pattern=r"^〒\s?\d{3}-\d{4}$"),
                "phone_number": create_field_with_point("string", pattern=r"^0\d{1,4}-\d{1,4}-\d{3,4}$"),
                "address": create_field_with_point("string"),
                "name_katakana": create_field_with_point("string")
            }
        },

        # Section 2: Representative (代理者)
        "Representative": {
            "type": "object",
            "description": """
                Extract Applicant fields STRICTLY AND EXCLUSIVELY from section 【2.代理者】.
                Do NOT use information from any other section.
                If a value is not explicitly present in this section, return null.
            """,
            "properties": {
                "degree": create_field_with_point("string", enum=["(一級) 建築士", "(二級) 建築士"]),
                "full_name": create_field_with_point("string"),
                "office_name": create_field_with_point("string"),
                "postal_code": create_field_with_point("string", pattern=r"^〒\s?\d{3}-\d{4}$"),
                "address": create_field_with_point("string"),
                "phone_number": create_field_with_point("string", pattern=r"^0\d{1,4}-\d{1,4}-\d{3,4}$"),
                "registration_number": create_field_with_point("string", pattern=r"^\d{6}$"),
                "provincial_registration_number": create_field_with_point("string", pattern=r"^(\d{2}A\d{5}|\d{5})$")
            }
        },

        # Section 5: Construction Supervisor (工事監理者)
        "ConstructionSupervisor": {
            "type": "object",
            "description": """
                Extract Applicant fields STRICTLY AND EXCLUSIVELY from section【工事監理者】.
                Do NOT use information from any other section, such as 【3. 設計者】.
                If a value is not explicitly present in this section, return null.
            """,
            "properties": {
                "degree": create_field_with_point("string", enum=["(一級) 建築士", "(二級) 建築士"]),
                "full_name": create_field_with_point("string"),
                "office_name": create_field_with_point("string"),
                "postal_code": create_field_with_point("string", pattern=r"^〒\s?\d{3}-\d{4}$"),
                "address": create_field_with_point("string"),
                "phone_number": create_field_with_point("string", pattern=r"^0\d{1,4}-\d{1,4}-\d{3,4}$"),
                "design_documents": create_field_with_point("string"),
                "registration_number": create_field_with_point("string", pattern=r"^\d{6}$"),
                "provincial_registration_number": create_field_with_point("string", pattern=r"^(\d{2}A\d{5}|\d{5})$")
            }
        },

        # Section 6: Construction Worker (工事施工者)
        "ConstructionWorker": {
            "type": "object",
            "description": """
                Extract Applicant fields STRICTLY AND EXCLUSIVELY from section 【6.工事施工者】.
                Do NOT use information from any other section.
                If a value is not explicitly present in this section, return null.
            """,
            "properties": {
                "full_name": create_field_with_point("string"),
                "office_name": create_field_with_point("string"),
                "postal_code": create_field_with_point("string", pattern=r"^〒\s?\d{3}-\d{4}$"),
                "address": create_field_with_point("string"),
                "phone_number": create_field_with_point("string", pattern=r"^0\d{1,4}-\d{1,4}-\d{3,4}$")
            }
        },

        # Document Number
        "document_number": create_field_with_point(
            "string",
            pattern=r"^(第\s*)?[A-Z]{2}\s\d{2}\s-\s\d{5}$",
            description=(
                "Extract from section 【3.確認済証番号】"
                "Document identification number, usually located on the first page of the form "
                "and not associated with any specific section. May optionally start with the "
                "Japanese prefix '第', followed by an alphanumeric code such as 'HK 12 - 34567'."
            )
        ),

        # Type of Construction
        "TypeOfConstruction": {
            "type": "object",
            "description": """
                Extract Applicant fields STRICTLY AND EXCLUSIVELY from section 【3.工事種別】or 【2.工事種別】.
                Do NOT use information from any other section.
                If a value is not explicitly present in this section, return null.
            """,
            "properties": {
                "classification_article_10": create_field_with_point("string")
            }
        },

        # Construction Information
        "ConstructionInfo": {
            "type": "object",
            "description": """
                Extract Applicant fields STRICTLY AND EXCLUSIVELY from section 【15.工事着手予定年月日】, 【16.工事完了予定年月日】, 【17.特定工程工事終了予定年月日】, 【6.工事着手年月日】, 【7.工事完了予定年月日】, 【8.特定工程】.
                Do NOT use information from any other section.
                If a value is not explicitly present in this section, return null.
                specific_process: This field contains only the name or description of the construction action.
            """,
            "properties": {
                "place_lot_number": create_field_with_point("string"),
                "start_date": create_field_with_point("string"),
                "expected_completion_date": create_field_with_point("string"),
                "specific_process": create_field_with_point("string")
            }
        }
    },
    "required": [],
    "additionalProperties": False
}
