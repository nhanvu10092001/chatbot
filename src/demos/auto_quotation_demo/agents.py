import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Annotated, Any, Dict, List, Optional

import openpyxl
import requests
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
from structs import FunctionGroupEST, FunctionListEST
from typing_extensions import TypedDict
from utils import flatten_quotation_response

load_dotenv("./.env")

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
            "sub_functions": "null or array of sub-functions"  # Optional: nested sub-functions
        }
    ]
}

FUNCTION_LIST_TEMPLATE = {
    "function_groups": [
        # Array of function groups following the FUNCTION_GROUP_TEMPLATE
    ]
}

@tool
def multiply(a: int, b: int) -> int:
    """Multiply two numbers."""
    return a * b


def generate_function_group(
    project_name: str, 
    requirement_summary: str, 
    function_type: str,
    **kwargs
) -> Optional[FunctionGroupEST]:
    """
    Generate a single function group based on the project requirements and function type.
    Uses a strict JSON template to ensure consistent output.
    
    Args:
        client: OpenAI client instance
        project_name: Name of the project
        requirement_summary: Summary of project requirements
        function_type: Type of function group to generate (e.g., "Frontend", "Backend", "Authentication")
        **kwargs: Additional keyword arguments
        
    Returns:
        FunctionGroupEST object or None if generation failed
    """
    
    client = OpenAI()
    res = requests.get("https://jaguar-model-apparently.ngrok-free.app/elastic_query", json= {"query": requirement_summary, "k": 1})
    
    response_json = json.loads(res.content.decode('utf-8'))
    previous_estimation_metadata = response_json.get('metadata', [])
    
    # Create a detailed prompt with explicit JSON template instructions
    prompt = f"""
        For the project "{project_name}" with the following requirements:
        
        {requirement_summary}
        
        Generate ONLY ONE detailed function group for the {function_type} component.
        Include appropriate sub-functions, descriptions, and effort estimates (UI and API efforts).
        
        Your response MUST follow this exact JSON structure:
        
        {{
        "name": "Function Group Name", 
        "desc": "Detailed description of the function group",
        "ui_effort": number or null, 
        "api_effort": number or null,
        "sub_functions": [
            {{
            "name": "Sub-Function Name",
            "desc": "Detailed description of the sub-function",
            "ui_effort": number or null,
            "api_effort": number or null,
            "sub_functions": null or array of sub-functions
            }},
            ... additional sub-functions
        ],
        "matched_function_reference": "Function from previous project that is being referenced"
        }}
        
        Notes on each field:
        1. "name": Should be descriptive and specific to this function group
        2. "desc": Should be a detailed description of what this function does
        3. "ui_effort": Numeric estimate of UI development effort (in hours), or null if not applicable
        4. "api_effort": Numeric estimate of API development effort (in hours), or null if not applicable
        5. "sub_functions": Array of sub-functions or null if none
        6. "matched_function_reference": Should reference the specific function or feature from the **previous project** that is used to generate this estimation. This is the function that best matches the current requirements and serves as the basis for the current estimation.
        
        Important rules:
        - Function names should be specific, not generic
        - All estimates should be realistic for the described scope
        - For purely UI components, api_effort should be null
        - For purely backend components, ui_effort should be null
        - Provide at least 2-3 sub-functions where appropriate
        
        Additional information from previous estimations for reference:
        Here are some function estimation details from past projects: {json.dumps(previous_estimation_metadata, ensure_ascii=False)}
        Based on the above, find the most relevant estimation for the current {function_type} component (if it has one).
        Explain which function or feature from the previous project you are referencing to generate this estimation.
        Use the details and effort estimates from the past to generate the estimation for the new function.
    """
    
    messages = [
        {
            "role": "system",
            "content": f"""You are generating a single function group for the {function_type} component of a project.
            You must follow the exact JSON structure specified in the user's request.
            Do not include any explanations outside the JSON object.
            The output must be a valid JSON object with all required fields.
            Ensure all field types match what is expected (strings, numbers, nulls, arrays).
            """,
        },
        {
            "role": "user",
            "content": prompt,
        },
    ]
    
    # Add any additional context from kwargs
    for key, value in kwargs.items():
        messages.append({"role": "user", "content": f"{key}: {value}"})
    
    try:
        completion = client.beta.chat.completions.parse(
            model="gpt-4o-mini",
            messages=messages,
            response_format=FunctionListEST,
        )
        message = completion.choices[0].message
        
        if message.parsed and message.parsed.function_groups:
            # Return the first (and should be only) function group
            matched_function_reference = json.loads(message.content).pop("matched_function_reference", None)
            if matched_function_reference:
                print(f"[INFO] Matched function reference: {matched_function_reference}")
            
            return message.parsed.function_groups[0]
        else:
            print(f"Failed to generate {function_type} function group.")
            return None
    except Exception as e:
        print(f"Error generating {function_type} function group: {str(e)}")
        return None


@tool
def create_estimation_file(
    project_name: str, requirement_summary: str, **kwargs
) -> str:
    """
    Create an estimation file based on the requirements using parallel processing
    to generate function groups independently, following a strict JSON template.

    Args:
        project_name (str): The name of the project.
        requirement_summary (str): summary all requirement of the project as text
        **kwargs: Additional keyword arguments that could include:
            - function_types: List of function types to generate (optional)
            - max_workers: Number of parallel processes (optional)
            - tech_stack: Technology stack being used (optional)
            - timeline: Project timeline (optional)
            - priority_features: List of priority features (optional)
    Returns:
        str: an url concatenated with API path to download the file
    """
    client = OpenAI()
    
    # Default function types if not provided
    default_function_types = [
        "Frontend Development", 
        "Backend Development", 
        "Database", 
        "Authentication",
        "Core Business Logic"
    ]
    
    function_types = kwargs.pop('function_types', default_function_types)
    
    # Default maximum workers
    max_workers = kwargs.pop('max_workers', min(os.cpu_count(), len(function_types)))
    
    # First, determine the high-level architecture based on requirements
    init_messages = [
        {
            "role": "system",
            "content": """You are analyzing a project to determine its functional architecture.
            Your response should ONLY include a list of 4-6 function groups as bullet points.
            Each function group should be a major component or system of the project.
            Do not include any explanations or additional text.""",
        },
        {
            "role": "user",
            "content": f"""
            Based on the following project requirements:
            
            {requirement_summary}
            
            Identify the main functional components/areas for this project. 
            Just list 4-6 key function groups that would be appropriate for this project.
            Format your response as bullet points starting with either "- " or "* ".
            """,
        },
    ]
    
    try:
        # Get customized function types based on the project requirements
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=init_messages,
        )
        message_content = completion.choices[0].message.content
        
        # Extract function types from the response if available
        if message_content:
            extracted_types = [
                line.strip().replace("- ", "").replace("* ", "").strip()
                for line in message_content.split("\n")
                if line.strip() and (line.strip().startswith("- ") or line.strip().startswith("* "))
            ]
            
            if extracted_types and len(extracted_types) >= 3:  # Ensure we have at least 3 valid function types
                function_types = extracted_types
            else:
                print("Extracted types insufficient, using default types")
    except Exception as e:
        print(f"Error determining function types: {str(e)}. Using default types.")
        
    print(f"Generating function groups for: {function_types}")
    
    function_groups = []
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        future_to_type = {
            executor.submit(generate_function_group, project_name, requirement_summary, func_type, **kwargs): func_type
            for func_type in function_types
        }
        
        # Process results as they complete
        for future in as_completed(future_to_type):
            func_type = future_to_type[future]
            try:
                result = future.result()
                if result:
                    function_groups.append(result)
                    print(f"Successfully generated {func_type} function group")
            except Exception as e:
                print(f"Function group generation for {func_type} failed: {str(e)}")
    
    if not function_groups:
        return "Error: No function groups could be generated."
    
    # Flattened data for Excel
    rows_to_paste = []
    for fg in function_groups:
        rows_to_paste.extend(flatten_quotation_response(fg, level=0))
    
    # Path to the original file
    original_file_path = "./src/demos/auto_quotation_demo/est_template.xlsx"
    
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


def build_chat_agent() -> CompiledStateGraph:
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
    memory = MemorySaver()

    class State(TypedDict):
        messages: Annotated[list, add_messages]

    graph_builder = StateGraph(State)
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.3)
    llm_with_tools = llm.bind_tools([multiply, create_estimation_file])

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