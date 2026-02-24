from pydantic import BaseModel
from typing import Literal, Optional


class HybridOCRInput(BaseModel):
    image_id: str


class SectionKIEInput(BaseModel):
    image_id: str
    backend: Optional[Literal["layoutxlm", "lilt", "ensemble"]] = "layoutxlm"
  