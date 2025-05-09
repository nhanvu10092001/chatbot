from typing import Optional, List
from pydantic import BaseModel

class FunctionGroupEST(BaseModel):
    name: str  # Name of the Function Group, Function, or Sub Function
    desc: Optional[str] = None  # Description of the Function Group, Function, or Sub Function
    ui_effort: Optional[float] = None  # UI effort, only present if there are no sub_functions
    api_effort: Optional[float] = None  # API effort, only present if there are no sub_functions
    sub_functions: Optional[List["FunctionGroupEST"]] = []  # List of Sub Functions

    class Config:
        # Configuration to support recursive references
        arbitrary_types_allowed = True

class FunctionListEST(BaseModel):
    function_groups: List[FunctionGroupEST] = []  # List of Function Groups
    
    
class Query(BaseModel):
    query: str  # The query string
    k: int = 1 # The number of top results to return