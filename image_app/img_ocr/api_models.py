from pydantic import BaseModel


class REINVOCRInput(BaseModel):
    image_id: str
    language: str = "Japanese"  # Default language is Japanese if not provided

class DLOCRInput(BaseModel):
    image_id: str
