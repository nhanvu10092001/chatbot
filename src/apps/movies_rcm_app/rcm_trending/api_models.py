from typing import Dict, List, Optional
from pydantic import BaseModel

class Movie(BaseModel):
    title: str
    year: str
    vote_count: int
    vote_average: int
    popularity: float
    wr: float
    genres: Optional[List[str]]= None

class ChartsResponse(BaseModel):
    charts: Dict[str, List[Movie]]