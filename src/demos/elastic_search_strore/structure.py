from pydantic import BaseModel
class Query(BaseModel):
    query: str  # The query string
    k: int = 1 # The number of top results to return