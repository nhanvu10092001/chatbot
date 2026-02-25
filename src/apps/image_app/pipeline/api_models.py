from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel


class PipelineExtractInput(BaseModel):
    image_id: str
    pipeline_type: Literal["section_kie", "hybrid_ocr"]
    options: Optional[Dict[str, Any]] = {}
    """
    pipeline_type:
        "section_kie" → Section-based OCR + KIE (LayoutXLM / LiLT / Ensemble)
        "hybrid_ocr"  → Classic OCR + KIE pipeline

    options (optional, forwarded as-is to the consumer):
        backend: "layoutxlm" | "lilt" | "ensemble"   (section_kie only)
    """
