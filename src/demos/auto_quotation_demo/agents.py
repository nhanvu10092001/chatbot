import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Annotated, Any, Dict, List, Optional

import openpyxl
import requests
from dotenv import load_dotenv
from langchain.tools import BaseTool
from langchain_core.messages import SystemMessage, AIMessage, HumanMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent
from typing_extensions import TypedDict

from logging import getLogger
logger = getLogger(__name__)


# load_dotenv("./.env")

# Define strict JSON templates for function groups
FUNCTION_GROUP_TEMPLATE = {
    "name": "string",  # Required: Name of the function group
    "desc": "string",  # Required: Description of the function group
    "ui_effort": "number or null",  # Required: UI effort estimation (can be null)
    "api_effort": "number or null",  # Required: API effort estimation (can be null)
    "sub_functions": [  # Optional: List of sub-functions (can be null or empty array)
        {
            "name": "string",  # Required for each sub-function
            "desc": "string",  # Required for each sub-function
            "ui_effort": "number or null",  # Required for each sub-function (can be null)
            "api_effort": "number or null",  # Required for each sub-function (can be null)
            "sub_functions": "null or array of sub-functions",  # Optional: nested sub-functions
        }
    ],
}

FUNCTION_LIST_TEMPLATE = {
    "function_groups": [
        # Array of function groups following the FUNCTION_GROUP_TEMPLATE
    ]
}


async def create_agent(tools: list) :
    """
    Builds a chat agent using a state graph and tools for handling user interactions
    related to software requirement gathering and estimation file creation.

    The chat agent is designed to:
    - Act as "BobyBeull," an IT professional focused on gathering detailed software
        requirements from users.
    - Ensure the conversation stays on-topic and relevant to the project requirements.
    - Use tools to process user inputs and generate an estimation file using parallel processing.
    - Provide a URL for the user to access the generated estimation file via the
        `/get_estimation_file` API.

    Returns:
            graph (StateGraph): A compiled state graph representing the chat agent's
            workflow, including message handling, tool invocation, and state transitions.

    Workflow:
    1. Initializes the chat agent's memory and state.
    2. Ensures the first message is a system message introducing the agent's role.
    3. Uses a language model (ChatOpenAI) to process user messages and invoke tools.
    4. Adds nodes and edges to the state graph for chatbot logic and tool usage.
    5. Returns to the chatbot after any tool invocation to decide the next step.

    Tools:
    - `multiply`: A tool for performing multiplication operations.
    - `create_estimation_file`: A tool for generating estimation files based on
        gathered requirements, using parallel processing for improved performance.

    API Endpoint:
    - The agent provides a URL for the user to access the estimation file in the
        format: `http://:8001/get_estimation_file?url=<url>`.
    """
    class State(TypedDict):
        messages: list
    async def chatbot(state: State):
        if state["messages"] == [] or not isinstance(
            state["messages"][0], SystemMessage
        ):
            # If the first message is not a system message, add one
            state["messages"].insert(
                0,
                SystemMessage(
                    content="""Your name is BobyBeull. You work for an IT company, where your main role is to gather information from users about their software requirements. 

                        IMPORTANT: Before creating an estimation file, you MUST collect ALL required information:
                        1. Project name (required)
                        2. A comprehensive requirement summary (required) - this must be a complete summary of all requirements discussed, including technology stack, key features, scope, timeline, and any specific requirements
                        3. Any additional relevant details about the project

                        Your goal is to collect detailed information about:
                        - Project scope and purpose
                        - Primary features and functionality
                        - Technology stack and preferences
                        - User roles and requirements
                        - Timeline expectations
                        - Budget constraints
                        - Integration requirements
                        - Any specific technical challenges

                        Only after you have collected ALL this information should you call the create_estimation_file tool, which will use a multi-processing approach to create a detailed estimation following a strict JSON template.

                        When gathering requirements:
                        - Ask focused questions to understand the project scope, features, timeline, and technical specifications
                        - Confirm your understanding of requirements before proceeding
                        - Ensure you've compiled a complete requirement_summary before generating the estimation file
                        - Make sure to ask specifically about technology stack preferences

                        After creating the file, provide the URL to the user and instruct them to access it via the /get_estimation_file API: :8001/get_estimation_file?url=<url>."""
                ),
            )
        # from langchain_mcp_adapters.tools import load_mcp_tools
        # client = MultiServerMCPClient(
        # {
        #     "create_estimation_file": {
        #         # make sure you start your weather server on port 8000
        #         "url": "http://:2211/sse",
        #         "transport": "sse",
        #     }
        # }
        # )
        
        # # await client.__aenter__()
        # async with client.session("create_estimation_file") as session:
        #     tools = await load_mcp_tools(session)
        message = await llm.bind_tools(tools).ainvoke(state["messages"])
        return message

    # memory = MemorySaver()



    graph_builder = StateGraph(input=State, output=AIMessage)
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.3)
    
    graph_builder.add_node("chatbot", chatbot)
    tool_node = ToolNode(tools=tools)
    graph_builder.add_node("tools", tool_node)

    graph_builder.add_conditional_edges(
        "chatbot",
        tools_condition,
    )

    # Any time a tool is called, we return to the chatbot to decide the next step
    graph_builder.add_edge("tools", "chatbot")
    graph_builder.add_edge(START, "chatbot")
    graph_builder.add_edge("chatbot", END)
    graph = graph_builder.compile()

    return graph
