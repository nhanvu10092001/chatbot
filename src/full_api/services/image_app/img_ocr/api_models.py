from pydantic import BaseModel
from typing import Optional

class REINVOCRInput(BaseModel):
    image_url: Optional[str] = None
    image_id: Optional[str] = None
    language: str = "Japanese"  # Default language is Japanese if not provided

class DLOCRInput(BaseModel):
    image_url: Optional[str] = None
    image_id: Optional[str] = None
