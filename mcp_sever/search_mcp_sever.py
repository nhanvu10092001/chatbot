from dotenv import load_dotenv
load_dotenv()


from typing import Annotated
from langchain_tavily import TavilySearch
from langchain_google_community import GoogleSearchAPIWrapper
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Auto Create Quotation", version="0.1.0", host="0.0.0.0", port=11100)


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

    return formatted_results


@mcp.tool()
def google_search_tool(
    query: Annotated[str, "The search query to find relevant information"],
    k: Annotated[int, "Number of results to return", {"default": 1}] = 1,
) -> str:
    """
    Perform a search using the Google Search API to find relevant information.
    Args:
        query (str): The search query to find relevant information.
        k (int): Number of results to return. Default is 1.
    Returns:
        str: The search results.
    """
    google_search = GoogleSearchAPIWrapper(k=k)
    results = google_search.run(query)
    return results


if __name__ == "__main__":
    mcp.run(transport="sse")
