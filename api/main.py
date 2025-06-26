import os

import uvicorn
from dotenv import load_dotenv

load_dotenv()
from langchain_postgres.chat_message_histories import PostgresChatMessageHistory

import asyncio
from fastapi import FastAPI, HTTPException, Query
from fastapi.concurrency import asynccontextmanager
from fastapi.responses import FileResponse, StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables.config import RunnableConfig
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres.shallow import AsyncShallowPostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import create_react_agent
from contextlib import asynccontextmanager
from pydantic import BaseModel, Field
import tempfile

class Message(BaseModel):
    input: str
    session_id: str

DB_URI = os.getenv(
    "DATA_BASE_URL", "postgresql://vupcln:vupcln@localhost:5432/chatbot_db"
)


models = {}
@asynccontextmanager
async def lifespan(app: FastAPI):
    
    # checkpointer = AsyncShallowPostgresSaver.from_conn_string(DB_URI)
    # memory = await checkpointer.__aenter__()
    # await memory.setup()
    memory = PostgresChatMessageHistory(DB_URI)
    agent = create_react_agent(
        model = ChatOpenAI(temperature=0),
        prompt = "you are a helpful assistant on daily tasks",
        checkpointer=memory
    )
    models["agent"] = agent
    yield


app = FastAPI(lifespan=lifespan, debug=True)



@app.post("/chat")
async def chat(message: Message):
    config = RunnableConfig(configurable={"thread_id": message.session_id})
    response = await models["agent"].ainvoke({"messages": ("human", message.input)}, config)
    return {"response": response["messages"][-1].content}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=11000)
