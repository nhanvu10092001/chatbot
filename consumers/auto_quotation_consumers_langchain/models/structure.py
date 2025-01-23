# from typing import Optional, List
# from pydantic import BaseModel

# class FunctionGroupEST(BaseModel):
#     name: str  # Name of the Function Group, Function, or Sub Function
#     desc: Optional[str]  # Description of the Function Group, Function, or Sub Function
#     ui_effort: Optional[float] # UI effort, only present if there are no sub_functions
#     api_effort: Optional[float]# API effort, only present if there are no sub_functions
#     # sub_functions: Optional[List["FunctionGroupEST"]] = []  # List of Sub Functions

#     # class Config:
#     #     # Configuration to support recursive references
#     #     arbitrary_types_allowed = True

# class FunctionListEST(BaseModel):
#     function_groups: List[FunctionGroupEST] = []  # List of Function Groups

from typing import Optional, List
from pydantic import BaseModel


class QuotationResponse(BaseModel):
    task: List[str]
    price: List[float]
    task_description: List[str]
    effort: List[float]
    total_price: List[float]
