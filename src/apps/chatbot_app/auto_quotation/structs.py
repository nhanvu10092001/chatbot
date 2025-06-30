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

class WeatherResponse(BaseModel):
    city: str = Field(..., description="City name")
    condition: str = Field(..., description="Weather condition")
    temperature: float = Field(..., description="Temperature in Celsius")
    humidity: float = Field(..., description="Humidity percentage")
    feels_like: str = Field(..., description="Feels like temperature in Celsius")
    
class DateTimeResponse(BaseModel):
    current_time: str = Field(..., description="Current time in HH:MM format")
    current_date: str = Field(..., description="Current date in YYYY-MM-DD format")
    timezone: str = Field(..., description="Timezone of the current date and time")