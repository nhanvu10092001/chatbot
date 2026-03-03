from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str
    session_id: str = Field(
        description="Unique identifier for the chat session",
        default="47eae332-c4e2-40d3-b9e2-c7687b80db0e",
    )
