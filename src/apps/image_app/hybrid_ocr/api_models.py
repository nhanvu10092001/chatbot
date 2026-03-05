from pydantic import BaseModel
from typing import Dict, Literal, Optional


class FieldSpec(BaseModel):
    description: Optional[str] = None


class HybridOCRInput(BaseModel):
    image_id: str
    extract_fields: Optional[Dict[str, FieldSpec]] = None
    prompt: Optional[str] = None

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "image_id": "string",
                "prompt": "",
                "extract_fields": {
                }
            }]
        }
    }

    


class SectionKIEInput(BaseModel):
    image_id: str
    backend: Optional[Literal["layoutxlm", "lilt", "ensemble"]] = "layoutxlm"
  