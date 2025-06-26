from dotenv import load_dotenv

load_dotenv()

import io
import json
import os
import requests
from datetime import datetime
import pytz
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Auto Create Quotation", version="0.1.0", host="0.0.0.0", port=11101)





@mcp.tool()
def get_time(timezone_str="UTC") -> str:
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
    return now.strftime("%Y-%m-%d %H:%M:%S")


@mcp.tool()
def get_weather(city: str) -> str:
    """
    Get current weather using WeatherAPI.com

    Args:
        city (str): City name (e.g., "Hanoi", "London")

    Returns:
        str: Weather description with temperature and condition
    """
    url = "http://api.weatherapi.com/v1/current.json"
    params = {
        "key": os.getenv("WEATHER_API_KEY"),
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

    return (
        f"Weather in {city}:\n"
        f"- Condition: {condition}\n"
        f"- Temp: {temp_c}°C (Feels like {feels_like}°C)\n"
        f"- Humidity: {humidity}%"
    )
