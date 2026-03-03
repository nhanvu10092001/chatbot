"""Agent Chatbot — Core agent setup using agent_tool_packages + deepagents.

Creates a Deep Agent with all registered tools from the
agent_tool_packages library. Supports both stateless and stateful
(with memory) conversations.

Usage:
    from chatbot import create_agent, chat

    agent = await create_agent()
    response = await chat(agent, "Bây giờ mấy giờ rồi?")
"""

import os
import sys

# ── Ensure agent_tool_packages is importable ────────────────────────
PACKAGE_SRC = os.path.join(
    os.path.dirname(__file__), "..", "..", "utils_packages", "agent_tool_packages", "src"
)
if PACKAGE_SRC not in sys.path:
    sys.path.insert(0, os.path.abspath(PACKAGE_SRC))

from deepagents import create_deep_agent
from langchain_openai import ChatOpenAI

# ── Import tool modules to trigger @register decorators ─────────────
from agent_tools import ServiceToolRegistry, MCPToolBridge

# Import utility tools (work standalone — no infrastructure needed)
import agent_tools.general.time_tool          # noqa: F401
import agent_tools.general.weather_tool       # noqa: F401
import agent_tools.general.web_search_tool    # noqa: F401
import agent_tools.general.knowledge_base_tool  # noqa: F401

# Import service tools (need MQ + Redis/MongoDB infrastructure)
import agent_tools.image.upload_tool          # noqa: F401
import agent_tools.image.blur_tool            # noqa: F401
import agent_tools.image.ocr_driver_license_tool  # noqa: F401
import agent_tools.image.ocr_receipt_invoice_tool  # noqa: F401


SYSTEM_PROMPT = """You are  Assistant — a helpful, multilingual AI assistant built by .

Your capabilities:
- 🕐 Get current time in any timezone (get_time)
- 🌤️ Check weather in any city (get_weather)
- 🔍 Search the web for current information (search_web)
- 📚 Search internal knowledge base (search_knowledge_base)
- 📤 Upload images from URL to internal storage (upload_image)
- 🔒 Blur faces and license plates in images (blur_image)
- 🪪 OCR for driver licenses — extract fields like name, address, etc. (ocr_driver_license)
- 🧾 OCR for receipts/invoices — extract items, amounts, dates, etc. (ocr_receipt_invoice)

Image processing workflow:
1. User provides an image URL → call upload_image first to get image_id and s3_path
2. Then call blur_image, ocr_driver_license, or ocr_receipt_invoice with image_id + s3_path
3. Always call upload_image BEFORE any other image tool.

Rules:
1. Always respond in the SAME language the user uses.
2. Use tools when the user asks for real-time info (time, weather, news, facts).
3. For image tasks, always upload first, then process.
4. Be concise but helpful. Format output nicely with bullet points when appropriate.
5. If a tool returns an error, explain the issue to the user politely.
"""


async def create_agent(
    model_name: str = "gpt-4o-mini",
    temperature: float = 0.3,
    mcp_server_url: str | None = None,
    checkpointer=None,
):
    """Create a Deep Agent with all registered tools.

    Args:
        model_name: OpenAI model name.
        temperature: LLM sampling temperature.
        mcp_server_url: Optional MCP server URL to load additional tools.
        checkpointer: Optional LangGraph checkpointer for conversation memory.

    Returns:
        LangGraph CompiledStateGraph (the deep agent).
    """
    # Optionally register MCP server tools
    if mcp_server_url:
        try:
            await MCPToolBridge.register_all(
                mcp_url=mcp_server_url, server_name="mcp_tools"
            )
            print(f"✅ Loaded MCP tools from {mcp_server_url}")
        except Exception as e:
            print(f"⚠️  Could not connect to MCP server: {e}")

    # Get all tools from registry
    tools = ServiceToolRegistry.get_all_langchain_tools()

    # Show registered tools
    print(f"\n📦 Registered {len(tools)} tools:")
    for tool in tools:
        print(f"   • {tool.name}: {tool.description[:60]}...")

    # Create LLM
    llm = ChatOpenAI(model=model_name, temperature=temperature)

    # Create Deep Agent (replaces create_react_agent)
    agent = create_deep_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
    )

    print(f"\n🤖 Deep Agent created with model={model_name}\n")
    return agent


async def chat(agent, message: str, config: dict | None = None) -> str:
    """Send a message to the agent and get a response.

    Args:
        agent: The compiled LangGraph agent.
        message: User message string.
        config: Optional RunnableConfig (for thread_id / memory).

    Returns:
        Agent response string.
    """
    config = config or {}
    response = await agent.ainvoke(
        input={"messages": message},
        config=config,
    )
    # The last message is the AI response
    return response["messages"][-1].content


async def chat_stream(agent, message: str, config: dict | None = None):
    """Stream agent responses token by token.

    Args:
        agent: The compiled LangGraph agent.
        message: User message string.
        config: Optional RunnableConfig (for thread_id / memory).

    Yields:
        Response content chunks as strings.
    """
    config = config or {}
    async for event in agent.astream_events(
        input={"messages": message},
        config=config,
        version="v2",
    ):
        kind = event["event"]
        if kind == "on_chat_model_stream":
            content = event["data"]["chunk"].content
            if content:
                yield content
