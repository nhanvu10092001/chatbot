from typing import List, Optional

from pydantic import BaseModel, Field


class FunctionGroupEST(BaseModel):
    name: str = Field(
        ..., description="Name of the Function Group, Function, or Sub Function"
    )
    desc: Optional[str] = Field(
        None, description="Description of the Function Group, Function, or Sub Function"
    )
    ui_effort: Optional[float] = Field(
        None, description="UI effort, only present if there are no sub_functions"
    )
    api_effort: Optional[float] = Field(
        None, description="API effort, only present if there are no sub_functions"
    )
    sub_functions: Optional[List["FunctionGroupEST"]] = Field(
        None, description="List of Sub Functions"
    )

    class Config:
        arbitrary_types_allowed = True


class FunctionListEST(BaseModel):
    function_groups: List[FunctionGroupEST] = Field(
        ..., description="List of Function Groups"
    )
    matched_function_reference: List[str] = Field(
        None, description="Related previous project's function references"
    )
