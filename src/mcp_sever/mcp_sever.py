import io
import json
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from typing import Annotated, Optional
import openpyxl
import pytz
import requests
from _utils import flatten_quotation_response
from langchain_core.messages import HumanMessage, SystemMessage
# from langchain_google_community import GoogleSearchAPIWrapper
from langchain_openai import ChatOpenAI
from langchain_tavily import TavilySearch
from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from structs import DateTimeResponse, FunctionGroupEST, WeatherResponse
from const import FASTAPI_HOST, FASTAPI_PORT, FS_BUCKET, AUTO_QUOTATION_BUCKET_PATH, SAMPLE_EST_FILE_PATH, WEATHER_API_KEY
from misc import s3_client, elastic_retrieve_embedding
from logs import logger
mcp = FastMCP("Auto Create Quotation", version="0.1.0", host="0.0.0.0", port=2211)


# ── HTTP endpoint: download estimation file from S3 ──────────────────
@mcp.custom_route("/get_estimation_file", methods=["GET"])
async def get_estimation_file(request: Request):
    url = request.query_params.get("url")
    if not url:
        return JSONResponse({"detail": "Missing 'url' query parameter"}, status_code=400)
    try:
        file_path = os.path.join(AUTO_QUOTATION_BUCKET_PATH, url)
        obj = s3_client.get_object(Bucket=FS_BUCKET, Key=file_path)
        file_bytes = obj["Body"].read()

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
        tmp.write(file_bytes)
        tmp.close()

        filename = os.path.splitext(url)[0] + ".xlsx"
        return FileResponse(
            tmp.name,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=filename,
        )
    except s3_client.exceptions.NoSuchKey:
        return JSONResponse({"detail": "File not found in MinIO"}, status_code=404)
    except Exception as e:
        logger.error(f"Error retrieving file: {e}")
        return JSONResponse({"detail": f"Error: {e}"}, status_code=500)



def save_to_s3(
    wb, project_name, bucket_name="fusi", object_path="auto_quotation"
) -> str:
    """
    Save a file to MinIO S3 storage.

    Args:
        wb: estimation workbook to be saved
        project_name: str, name of the project
        bucket_name="my-bucket": str, name of the project
        object_path=None: str, name of the project

    Returns:
        str: URL of the uploaded file.
    """
    # Convert project name to file-friendly format
    project_name = project_name.replace(" ", "_")
    file_name = f"{project_name}.xlsx"
    object_path = os.path.join(object_path, file_name)

    # Save Excel to a bytes buffer
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    # Create MinIO/S3-compatible client
    logger.info(f"Uploading {file_name} to bucket {bucket_name} at path {object_path}")
    s3_client.put_object(
        Bucket=FS_BUCKET,
        Key=object_path,
        Body=buffer,
        ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def generate_function_group(
    project_name: str,
    requirement_summary: str,
    function_type: str,
    k: int = 1,
    **kwargs,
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
    client = ChatOpenAI(model="gpt-4o-mini", temperature=0.3)
    structed_client = client.with_structured_output(FunctionGroupEST)
    try:
        previous_recorded_data = elastic_retrieve_embedding(query=requirement_summary, k=k)
        previous_estimation_metadata = previous_recorded_data.get("metadata", [])
    except Exception as e:
        logger.error(f"Failed to retrieve previous recorded data: {e}")
        previous_estimation_metadata = []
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
        SystemMessage(
            content=f"""You are generating a single function group for the {function_type} component of a project.
            You must follow the exact JSON structure specified in the user's request.
            Do not include any explanations outside the JSON object.
            The output must be a valid JSON object with all required fields.
            Ensure all field types match what is expected (strings, numbers, nulls, arrays).
            """,
        ),
        HumanMessage(
            content=prompt,
        ),
    ]

    # Add any additional context from kwargs
    for key, value in kwargs.items():
        messages.append(HumanMessage(content=f"{key}: {value}"))

    try:
        message = structed_client.invoke(input=messages)

        logger.info(f"Generated function group for {function_type}: {message}")
        if message and isinstance(message, FunctionGroupEST):
            return message
        else:
            logger.error(f"Failed to generate {function_type} function group.")
            return None
    except Exception as e:
        logger.info(f"Error generating {function_type} function group: {str(e)}")
        return None


@mcp.tool()
def create_estimation_file(
    project_name: str, requirement_summary: str, k: int = 1, **kwargs
) -> str:
    """
    Create an estimation file based on the requirements using parallel processing
    to generate function groups independently, following a strict JSON template.

    Args:
        project_name (str): The name of the project.
        requirement_summary (str): summary all requirement of the project as text
        k (int): Number of response project that you want to retrieve from the database. 1 is default value
        **kwargs: Additional keyword arguments that could include:
            - function_types: List of function types to generate (optional)
            - max_workers: Number of parallel processes (optional)
            - tech_stack: Technology stack being used (optional)
            - timeline: Project timeline (optional)
            - priority_features: List of priority features (optional)
    Returns:
        str: an url concatenated with API path to download the file
    """

    client = ChatOpenAI(model="gpt-4o-mini", temperature=0.3)
    # structed_client = client.with_structured_output(FunctionGroupEST)

    # Default function types if not provided
    default_function_types = [
        "Frontend Development",
        "Backend Development",
        "Database",
        "Authentication",
        "Core Business Logic",
    ]

    function_types = kwargs.pop("function_types", default_function_types)

    # Default maximum workers
    max_workers = kwargs.pop("max_workers", min(os.cpu_count(), len(function_types)))

    # First, determine the high-level architecture based on requirements
    init_messages = [
        HumanMessage(
            content="""You are analyzing a project to determine its functional architecture.
            Your response should ONLY include a list of 4-6 function groups as bullet points.
            Each function group should be a major component or system of the project.
            Do not include any explanations or additional text."""
        ),
        HumanMessage(
            content=f"""Based on the following project requirements:
            
            {requirement_summary}
            
            Identify the main functional components/areas for this project. 
            Just list 4-6 key function groups that would be appropriate for this project.
            Format your response as bullet points starting with either "- " or "* ".
            """
        ),
    ]

    try:
        # Get customized function types based on the project requirements
        message_content = client.invoke(
            input=init_messages,
        ).content
        logger.info(message_content)
        # Extract function types from the response if available
        if message_content:
            extracted_types = [
                line.strip().replace("- ", "").replace("* ", "").strip()
                for line in message_content.split("\n")
                if line.strip()
                and (line.strip().startswith("- ") or line.strip().startswith("* "))
            ]

            if (
                extracted_types and len(extracted_types) >= 3
            ):  # Ensure we have at least 3 valid function types
                function_types = extracted_types
            else:
                print("Extracted types insufficient, using default types")
    except Exception as e:
        print(f"Error determining function types: {str(e)}. Using default types.")

    print(f"Generating function groups for: {function_types}")

    function_groups = []
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        future_to_type = {
            executor.submit(
                generate_function_group,
                project_name,
                requirement_summary,
                func_type,
                k,
                **kwargs,
            ): func_type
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
    original_file_path =SAMPLE_EST_FILE_PATH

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

    save_to_s3(
        wb,
        project_name,
        bucket_name=FS_BUCKET,
        object_path=AUTO_QUOTATION_BUCKET_PATH,
    )
    file_key = f"{project_name}.xlsx"
    return f"http://{FASTAPI_HOST}:2211/get_estimation_file?url={file_key}"


@mcp.tool()
def tavily_search_tool(
    query: Annotated[str, "The search query to find relevant information"],
    k: Annotated[int, "Number of results to return", {"default": 1}] = 1,
) -> str:
    """
    Perform a search using the Tavily API to find relevant information.
    Args:
        query (str): The search query to find relevant information.
        k (int): Number of results to return. Default is 1.
    Returns:
        str: the search results formatted as a list of results
    """

    tavily_search = TavilySearch(max_results=k, topic="general")

    results = tavily_search.run(query, k=k)

    formatted_results = "\n\n".join(
        [f'{item["content"]}\nurl: {item["url"]} \n' for item in results["results"]]
    )
    logger.info(f"Search results: {formatted_results}")
    return formatted_results


@mcp.tool()
def get_time(timezone_str="UTC") -> DateTimeResponse:
    """
    Get the current time in a formatted string with specified timezone.

    Args:
        timezone_str (str): Timezone string, e.g., "Asia/Ho_Chi_Minh", "UTC".

    Returns:
        str: Current time in "YYYY-MM-DD HH:MM:SS" format in the specified timezone.
    """
    try:
        tz = pytz.timezone(timezone_str)
    except pytz.UnknownTimeZoneError:
        raise ValueError(f"Unknown timezone: {timezone_str}")

    now = datetime.now(tz)
    logger.info(f"Current time in {timezone_str}: {now}")
    return DateTimeResponse(
        current_time=now.strftime("%H:%M"),
        current_date=now.strftime("%Y-%m-%d"),
        timezone=timezone_str
    )


@mcp.tool()
def get_weather(city: str) -> WeatherResponse:
    """
    Get current weather using WeatherAPI.com

    Args:
        city (str): City name (e.g., "Hanoi", "London")

    Returns:
        str: Weather description with temperature and condition
    """
    url = "http://api.weatherapi.com/v1/current.json"
    params = {
        "key": WEATHER_API_KEY,
        "q": city,
        "lang": "en",  # "vi" for Vietnamese
        "aqi": "no",
    }

    response = requests.get(url, params=params)
    data = response.json()

    if response.status_code != 200 or "error" in data:
        return f"Error: {data.get('error', {}).get('message', 'Unknown error')}"

    condition = data["current"]["condition"]["text"]
    temp_c = data["current"]["temp_c"]
    feels_like = data["current"]["feelslike_c"]
    humidity = data["current"]["humidity"]

    return WeatherResponse(
        city=city,
        condition=condition,
        temperature=temp_c,
        humidity=humidity,
        feels_like=feels_like
    )


if __name__ == "__main__":
    mcp.run(transport="sse")
