from pydantic import BaseModel

class HybridOCRInput(BaseModel):
    image_id: str
  