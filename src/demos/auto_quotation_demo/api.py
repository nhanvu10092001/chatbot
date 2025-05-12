import os

from agents import build_chat_agent
from fastapi import FastAPI, HTTPException, Query
from fastapi.concurrency import asynccontextmanager
from fastapi.responses import FileResponse, StreamingResponse
from langchain_core.runnables.config import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from openai import OpenAI
from pydantic import BaseModel, Field

agents: dict[str, CompiledStateGraph] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load
    agents["chat"] = build_chat_agent()
    yield
    # Clean up


# FastAPI app setup
app = FastAPI(lifespan=lifespan, debug = True)


class ChatRequest(BaseModel):
    message: str
    session_id: str = Field(..., description="Unique identifier for the chat session")


@app.post("/chat")
async def chat_with_bot(request: ChatRequest):
    # Replace with actual LangGraph Agent API call
    response = {"reply": f"Echo: {request.message}", "session_id": request.session_id}
    return response


@app.get("/get_estimation_file")
async def get_estimation_file(
    url: str = Query(..., description="Path to the file on the server")
):
    """
    Get the estimation file from the provided URL (server file path).
    """
    if not os.path.exists(url):
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        path=url,
        filename=os.path.basename(url),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.post("/chat_with_agent")
async def chat_with_agent(request: ChatRequest):
    # Execute the LangGraph agent with memory and thread ID
    config = RunnableConfig(configurable={"thread_id": request.session_id})
    chat_agent = agents["chat"]
    response = chat_agent.stream(
        {"messages": [{"role": "user", "content": request.message}]},
        config=config,
        stream_mode="messages",
    )
    stream = to_stream(response)
    return StreamingResponse(stream)


def to_stream(response):
    for chunk in response:
        yield chunk[0].content
