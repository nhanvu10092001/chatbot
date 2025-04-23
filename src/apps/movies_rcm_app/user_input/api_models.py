from typing import Literal
from pydantic import BaseModel, Field


class UserInput(BaseModel):
    gender: Literal["M", "F"] = Field(..., description="Gender of the user")
    age: int = Field(..., description="Age category of the user, e.g., 1, 18, 25, etc.")
    occupation: str = Field(
        ..., description="Occupation of the user from the predefined list"
    )
