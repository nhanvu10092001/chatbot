
from pydantic import BaseModel


class ImageBlurInput(BaseModel):
    image_id: str
    syn: bool
