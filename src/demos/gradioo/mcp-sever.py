from mcp.server.fastmcp import FastMCP
import os
import json


mcp = FastMCP("Get Data from API")


# this is just dummy data
@mcp.tool()
def get_data_quotation(
    query: str
) -> str:
    """
    Get data quotation from API to create new quotation from this data
    """
    
    with open("/home/vupcln//gradio-llm-chat/json/off_shore.json", "r") as f:
        data = json.load(f)
    return str(data)



if __name__ == "__main__":
    mcp.run(transport="sse")