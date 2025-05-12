import json
from typing import Annotated

import openpyxl
from dotenv import load_dotenv
from langchain.tools import BaseTool
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from openai import OpenAI
from structs import FunctionListEST
from typing_extensions import TypedDict
from utils import flatten_quotation_response

load_dotenv("./.env")

@tool
def multiply(a: int, b: int) -> int:
    """Multiply two numbers."""
    return a * b


@tool
def create_estimation_file(
    project_name: str, requirement_summary: str = "", **kwargs
) -> str:
    """
    Create an estimation file based on the requirements. all the requirements are text only

    Args:
        project_name (str): The name of the project.
        requirement_summary (str): summary all requirement of the project as text
        **kwargs: Additional keyword arguments.
    Returns:
        str: an url concatenated with API path to download the file
    """
    client = OpenAI()
    messages = [
        {
            "role": "system",
            "content": "You are generating project's function groups.",
        },
        {
            "role": "user",
            "content": f"Create a function list for the project {project_name} with the following requirements: {requirement_summary}",
        },
    ]
    for key, value in kwargs.items():
        messages.append({"role": "user", "content": f"{key}: {value}"})

    completion = client.beta.chat.completions.parse(
        model="gpt-4o-mini",
        messages=messages,
        response_format=FunctionListEST,
    )
    message = completion.choices[0].message
    if message.parsed:
        print(message.parsed.function_groups)
        # Flattened data
        rows_to_paste = []
        for fg in message.parsed.function_groups:
            rows_to_paste.extend(flatten_quotation_response(fg, level=0))

        # Path to the original file
        original_file_path = "./src/demos/auto_quotation_demo/est_template.xlsx"  # Replace with the actual path

        # Open the Excel file
        wb = openpyxl.load_workbook(original_file_path)
        ws = wb["Offshore_Function List"]

        # Paste data into Excel starting from row 4
        start_row = 4
        for i, row_data in enumerate(rows_to_paste, start=start_row):
            for j, value in enumerate(row_data):
                ws.cell(row=i, column=j + 1, value=value)

        # Path to save the new Excel file
        project_name = project_name.replace(" ", "_")  # Replace spaces with underscores
        output_file_path = f"{project_name}.xlsx"
        wb.save(output_file_path)

        print(f"The file has been updated and saved at: {output_file_path}")
        return output_file_path
    else:
        print(message.refusal)
    return "Error: Unable to generate function groups."


def build_chat_agent() -> CompiledStateGraph:
    """
    Builds a chat agent using a state graph and tools for handling user interactions
    related to software requirement gathering and estimation file creation.

    The chat agent is designed to:
    - Act as "BobyBeull," an IT professional focused on gathering detailed software
        requirements from users.
    - Ensure the conversation stays on-topic and relevant to the project requirements.
    - Use tools to process user inputs and generate an estimation file.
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
        gathered requirements.

    API Endpoint:
    - The agent provides a URL for the user to access the estimation file in the
        format: `http://:8001/get_estimation_file?url=<url>`.
    """
    memory = MemorySaver()

    class State(TypedDict):
        messages: Annotated[list, add_messages]

    graph_builder = StateGraph(State)
    tools: list[BaseTool] = []
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.3)
    llm_with_tools = llm.bind_tools(tools)

    def chatbot(state: State):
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
                    2. A comprehensive requirement summary (required) - this must be a complete summary of all requirements discussed
                    3. Any additional relevant details about the project

                    Only after you have collected ALL this information should you call the create_estimation_file tool.

                    When gathering requirements:
                    - Ask focused questions to understand the project scope, features, timeline, and technical specifications
                    - Confirm your understanding of requirements before proceeding
                    - Ensure you've compiled a complete requirement_summary before generating the estimation file

                    After creating the file, provide the URL to the user and instruct them to access it via the /get_estimation_file API: :8001/get_estimation_file?url=<url>.""",
                ),
            )
        return {"messages": [llm_with_tools.invoke(state["messages"])]}

    graph_builder.add_node("chatbot", chatbot)

    tool_node = ToolNode(tools=[multiply, create_estimation_file])
    graph_builder.add_node("tools", tool_node)

    graph_builder.add_conditional_edges(
        "chatbot",
        tools_condition,
    )

    # Any time a tool is called, we return to the chatbot to decide the next step
    graph_builder.add_edge("tools", "chatbot")
    graph_builder.add_edge(START, "chatbot")
    graph = graph_builder.compile(checkpointer=memory)
    return graph
