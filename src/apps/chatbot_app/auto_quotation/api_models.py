from pydantic import BaseModel
from typing import Optional


class AutoQuotationInput(BaseModel):
    query: Optional[str]
    syn: Optional[str] = None
    rerank: Optional[bool] = False
