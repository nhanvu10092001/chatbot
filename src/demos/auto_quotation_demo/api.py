import os

import uvicorn
# from dotenv import load_dotenv

# load_dotenv()
# from langchain_postgres.chat_message_histories import PostgresChatMessageHistory
# import psycopg
import asyncio
import tempfile

import boto3
from agents import create_agent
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
from openai import OpenAI
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

DB_URI = os.getenv(
    "DATA_BASE_URL", "postgresql://vupcln:vupcln@localhost:5432/chatbot_db"
)

agents: dict[str, CompiledStateGraph] = {}
s3 = boto3.client(
    "s3",
    endpoint_url=os.getenv("FS_ENDPOINT"),  # API port, not web UI
    aws_access_key_id=os.getenv("FS_ACCESS_KEY"),
    aws_secret_access_key=os.getenv("FS_SECRET_KEY"),
    region_name="us-east-1",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # mcp_servers = settings.MCP_SERVERS
    client = MultiServerMCPClient(
        {
            "create_estimation_file": {
                "url": "http://127.0.0.1:2211/sse",
                "transport": "sse",
            }
        }
    )

    tools = await client.get_tools()
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.3)
    checkpointer = AsyncShallowPostgresSaver.from_conn_string(DB_URI)
    memory = await checkpointer.__aenter__()
    await memory.setup()

    agent = create_react_agent(
        model=llm,
        tools=tools,
        prompt="""Your name is BobyBeull. You work for an IT company, where your main role is Assistance Engineer.
        Your task is answering questions and providing information about the company's services, products, and policies. You are also responsible for creating estimation files based on user requests.
        You will receive a request to create an estimation file. The request will contain the necessary information to generate the file, such as the type of service, product details, and any specific requirements from the user. Your job is to process this request and create an estimation file in Excel format. After creating the file, provide the URL to the user and instruct them to access it via the /get_estimation_file API: :8001/get_estimation_file?url=<url>.""",
        checkpointer=memory,
    )

    agents["agent"] = agent

    yield 
    """
        yield is like return, but it pauses the function and remembers its state.
        The function becomes a generator or asynchronous generator (if using async def).
        You can resume the function after yield.
    """

# FastAPI app setup
app = FastAPI(lifespan=lifespan, debug=True)


class ChatRequest(BaseModel):
    message: str
    session_id: str = Field(
        description="Unique identifier for the chat session",
        default="47eae332-c4e2-40d3-b9e2-c7687b80db0e",
    )


@app.get("/get_estimation_file")
async def get_estimation_file(
    url: str = Query(
        ..., description="Object key (path) in MinIO, e.g., Health_Reminder_Bot.xlsx"
    )
):
    """
    Get the estimation file from MinIO using the object key.
    """
    try:
        file_path = os.path.join(os.getenv("AUTO_QUOTATION_BUCKET_PATH"), url)
        bucket_name = os.getenv("FS_BUCKET_NAME")
        obj = s3.get_object(Bucket=bucket_name, Key=file_path)
        file = obj["Body"].read()

        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
        temp_file.write(file)
        temp_file.close()

        return FileResponse(
            temp_file.name,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=f"{os.path.splitext(url)[0]}.xlsx",
        )
    except s3.exceptions.NoSuchKey:
        raise HTTPException(status_code=404, detail="File not found in MinIO")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving file: {str(e)}")


@app.post("/chat_with_agent")
async def chat_with_agent(request: ChatRequest):
    # Cấu hình RunnableConfig với thread_id là session_id
    config = RunnableConfig(configurable={"thread_id": request.session_id})

    # Khởi tạo đối tượng lưu trữ lịch sử hội thoại

    response = agents["agent"].astream(
        input={"messages": request.message}, config=config, stream_mode="messages"
    )
    stream = to_stream(response)
    return StreamingResponse(stream)


async def to_stream(response):
    async for chunk in response:
        if isinstance(chunk[0], AIMessage):
            yield chunk[0].content
