from dotenv import load_dotenv
load_dotenv()

import requests
from typing import Annotated
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Web Crawler Tools", version="0.1.0", host="0.0.0.0", port=11103)

@mcp.tool()
def get_webpage_content(url: Annotated[str, "The URL of the webpage to crawl."]) -> str:
    """
    Fetches the raw HTML content of a given URL.
    Args:
        url (str): The URL of the webpage.
    Returns:
        str: The raw HTML content of the webpage, or an error message.
    """
    try:
        response = requests.get(url)
        response.raise_for_status()  # Raise an HTTPError for bad responses (4xx or 5xx)
        return response.text
    except requests.exceptions.RequestException as e:
        return f"Error fetching webpage content from {url}: {e}"


@mcp.tool()
def extract_text_from_html(html_content: Annotated[str, "The HTML content from which to extract text."]) -> str:
    """
    Extracts readable text content from raw HTML.
    Args:
        html_content (str): The raw HTML content.
    Returns:
        str: The extracted plain text, or an error message.
    """
    from bs4 import BeautifulSoup
    try:
        soup = BeautifulSoup(html_content, 'html.parser')
        # Get text, removing script and style elements
        for script_or_style in soup(["script", "style"]):
            script_or_style.extract()
        text = soup.get_text()
        # Break into lines and remove leading/trailing space on each
        lines = (line.strip() for line in text.splitlines())
        # Break multi-headlines into a line each
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        # Drop blank lines
        text = '\n'.join(chunk for chunk in chunks if chunk)
        return text
    except Exception as e:
        return f"Error extracting text from HTML: {e}"

if __name__ == "__main__":
    mcp.run(transport="sse")
