from typing import Optional, List
from pydantic import BaseModel


class QuotationResponse(BaseModel):
    task: List[str]
    price: List[float]
    task_description: List[str]
    effort: List[float]
    total_price: List[float]