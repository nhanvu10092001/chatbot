"""Daily Personal AI Agent Tool Suite — Web Search, Webpage Reader, Weather, Time, YouTube, Calculator, Persistent Memory & Daily Tasks."""

import ast
import asyncio
import datetime as dt
import decimal
import fractions
import html
import json
import logging
import math
import os
import re
import statistics
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus, unquote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.services.memory_service import (
    delete_user_memory,
    list_active_tasks,
    manage_task,
    save_user_memory,
    search_user_memories,
)

logger = logging.getLogger("BE.agent.daily_tools")

_WMO_WEATHER_CODES: Dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


# =====================================================================
# 1. Date & Time Tool
# =====================================================================


class GetCurrentTimeInput(BaseModel):
    """Input schema for getting the current date and time."""

    timezone_str: str = Field(
        default="Asia/Ho_Chi_Minh",
        description=(
            "IANA timezone name (e.g., 'Asia/Ho_Chi_Minh', 'UTC', 'Asia/Tokyo', 'America/New_York', 'Europe/London'). "
            "Defaults to 'Asia/Ho_Chi_Minh'."
        ),
    )


def get_current_time(timezone_str: str = "Asia/Ho_Chi_Minh") -> str:
    """Get the current date, time, day of week, and ISO timestamp in the requested timezone."""
    tz_name = (timezone_str or "Asia/Ho_Chi_Minh").strip()
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        try:
            import pytz
            tz = pytz.timezone(tz_name)  # type: ignore[assignment]
        except Exception:
            return json.dumps(
                {
                    "error": f"Unknown timezone '{tz_name}'. Use standard IANA format such as 'Asia/Ho_Chi_Minh', 'UTC', or 'America/New_York'."
                },
                ensure_ascii=False,
            )

    now = dt.datetime.now(tz)
    iso_cal = now.isocalendar()
    return json.dumps(
        {
            "timezone": tz_name,
            "iso_timestamp": now.isoformat(),
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "day_of_week": now.strftime("%A"),
            "week_of_year": iso_cal.week,
            "utc_offset": now.strftime("%z"),
        },
        ensure_ascii=False,
    )


async def get_current_time_async(timezone_str: str = "Asia/Ho_Chi_Minh") -> str:
    return get_current_time(timezone_str=timezone_str)


# =====================================================================
# 2. Weather Tool (WeatherAPI.com + Open-Meteo Zero-Key Fallback)
# =====================================================================


class GetWeatherInput(BaseModel):
    """Input schema for getting current weather and forecast for a city."""

    city: str = Field(
        default="Ho Chi Minh City",
        description="City or location name (e.g., 'Ho Chi Minh City', 'Hanoi', 'Da Nang', 'Tokyo', 'London').",
    )


async def _fetch_weather_async(city: str) -> Dict[str, Any]:
    clean_city = (city or "Ho Chi Minh City").strip()
    weather_api_key = os.getenv("WEATHER_API_KEY", "").strip()

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        # Path A: WeatherAPI.com if API key is configured
        if weather_api_key:
            try:
                resp = await client.get(
                    "https://api.weatherapi.com/v1/forecast.json",
                    params={"key": weather_api_key, "q": clean_city, "days": 3},
                )
                resp.raise_for_status()
                data = resp.json()
                loc = data.get("location", {})
                cur = data.get("current", {})
                forecast_days = []
                for fd in data.get("forecast", {}).get("forecastday", []):
                    day_obj = fd.get("day", {})
                    forecast_days.append(
                        {
                            "date": fd.get("date"),
                            "min_temp_c": day_obj.get("mintemp_c"),
                            "max_temp_c": day_obj.get("maxtemp_c"),
                            "condition": day_obj.get("condition", {}).get("text", ""),
                            "chance_of_rain_pct": day_obj.get("daily_chance_of_rain"),
                        }
                    )
                return {
                    "provider": "weatherapi",
                    "city": loc.get("name", clean_city),
                    "country": loc.get("country", ""),
                    "local_time": loc.get("localtime", ""),
                    "temp_c": cur.get("temp_c"),
                    "feels_like_c": cur.get("feelslike_c"),
                    "condition": cur.get("condition", {}).get("text", ""),
                    "humidity_pct": cur.get("humidity"),
                    "wind_kph": cur.get("wind_kph"),
                    "uv_index": cur.get("uv"),
                    "forecast_3_days": forecast_days,
                }
            except Exception as e:
                logger.warning(f"WeatherAPI failed for '{clean_city}', falling back to Open-Meteo: {e}")

        # Path B: Open-Meteo (Zero API key required)
        geo_resp = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": clean_city, "count": 1, "language": "en", "format": "json"},
        )
        geo_resp.raise_for_status()
        geo_data = geo_resp.json()
        results = geo_data.get("results") or []
        if not results:
            return {"error": f"Could not find coordinates for city '{clean_city}'."}

        loc = results[0]
        lat = loc["latitude"]
        lon = loc["longitude"]
        resolved_name = loc.get("name", clean_city)
        country = loc.get("country", "")
        tz = loc.get("timezone", "auto")

        wx_resp = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": tz,
                "forecast_days": 3,
            },
        )
        wx_resp.raise_for_status()
        wx = wx_resp.json()
        cur = wx.get("current", {})
        daily = wx.get("daily", {})

        w_code = int(cur.get("weather_code", 0))
        forecast_days = []
        dates = daily.get("time", [])
        mins = daily.get("temperature_2m_min", [])
        maxs = daily.get("temperature_2m_max", [])
        codes = daily.get("weather_code", [])
        rains = daily.get("precipitation_probability_max", [])
        for i in range(min(len(dates), 3)):
            c_i = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
            forecast_days.append(
                {
                    "date": dates[i],
                    "min_temp_c": mins[i] if i < len(mins) else None,
                    "max_temp_c": maxs[i] if i < len(maxs) else None,
                    "condition": _WMO_WEATHER_CODES.get(c_i, f"Code {c_i}"),
                    "chance_of_rain_pct": rains[i] if i < len(rains) else None,
                }
            )

        return {
            "provider": "open-meteo",
            "city": resolved_name,
            "country": country,
            "coordinates": {"latitude": lat, "longitude": lon},
            "temp_c": cur.get("temperature_2m"),
            "feels_like_c": cur.get("apparent_temperature"),
            "condition": _WMO_WEATHER_CODES.get(w_code, f"Weather code {w_code}"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "wind_kph": cur.get("wind_speed_10m"),
            "forecast_3_days": forecast_days,
        }


async def get_weather_async(city: str = "Ho Chi Minh City") -> str:
    try:
        res = await _fetch_weather_async(city)
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Weather lookup failed for '{city}': {e}")
        return json.dumps({"error": f"Weather lookup failed for '{city}': {str(e)}"}, ensure_ascii=False)


def get_weather(city: str = "Ho Chi Minh City") -> str:
    return asyncio.run(get_weather_async(city=city))


# =====================================================================
# 3. Web Search Tool (Tavily + DuckDuckGo + Wikipedia Fallback)
# =====================================================================


class SearchWebInput(BaseModel):
    """Input schema for searching the live web."""

    query: str = Field(
        description="Clear search query to look up current events, facts, documentation, news, or live web information."
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of web search results to return (default: 5, max: 10).",
    )


def _strip_html_tags(raw_html: str) -> str:
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>[\s\S]*?</\1>", " ", raw_html, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_ddg_redirect_url(raw_href: str) -> str:
    if "uddg=" in raw_href:
        m = re.search(r"[?&]uddg=([^&]+)", raw_href)
        if m:
            return unquote(m.group(1))
    if raw_href.startswith("//"):
        return "https:" + raw_href
    return raw_href


async def _search_web_async(query: str, max_results: int = 5) -> Dict[str, Any]:
    clean_q = (query or "").strip()
    if not clean_q:
        return {"error": "Search query cannot be empty."}
    k = max(1, min(10, int(max_results or 5)))

    # 1. Try Tavily API if configured
    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    if tavily_key:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": tavily_key,
                        "query": clean_q,
                        "max_results": k,
                        "include_answer": True,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                results = [
                    {
                        "title": item.get("title", ""),
                        "url": item.get("url", ""),
                        "snippet": item.get("content", ""),
                    }
                    for item in data.get("results", [])[:k]
                ]
                if results:
                    return {
                        "provider": "tavily",
                        "query": clean_q,
                        "answer_summary": data.get("answer"),
                        "results": results,
                    }
        except Exception as e:
            logger.warning(f"Tavily search failed, falling back to DuckDuckGo: {e}")

    # 2. Try duckduckgo_search / ddgs package if installed
    try:
        from duckduckgo_search import DDGS  # type: ignore

        def _run_ddgs():
            with DDGS() as ddgs:
                return list(ddgs.text(clean_q, max_results=k))

        ddg_items = await asyncio.to_thread(_run_ddgs)
        if ddg_items:
            return {
                "provider": "duckduckgo",
                "query": clean_q,
                "results": [
                    {
                        "title": item.get("title", ""),
                        "url": item.get("href") or item.get("url", ""),
                        "snippet": item.get("body") or item.get("snippet", ""),
                    }
                    for item in ddg_items[:k]
                ],
            }
    except Exception:
        pass

    # 3. Zero-dependency DuckDuckGo HTML scraping fallback via httpx
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
    }
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
        try:
            resp = await client.get(
                "https://html.duckduckgo.com/html/",
                params={"q": clean_q},
            )
            if resp.status_code == 200:
                html_body = resp.text
                results = []
                block_pattern = re.compile(
                    r'<a[^>]*class="[^"]*result__a[^"]*"[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>[\s\S]*?'
                    r'(?:<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>([\s\S]*?)</a>|<div[^>]*class="[^"]*result__snippet[^"]*"[^>]*>([\s\S]*?)</div>)',
                    re.IGNORECASE,
                )
                for match in block_pattern.finditer(html_body):
                    raw_url = match.group(1)
                    title_html = match.group(2)
                    snippet_html = match.group(3) or match.group(4) or ""
                    url = _extract_ddg_redirect_url(html.unescape(raw_url))
                    title = _strip_html_tags(title_html)
                    snippet = _strip_html_tags(snippet_html)
                    if title and url:
                        results.append({"title": title, "url": url, "snippet": snippet})
                    if len(results) >= k:
                        break
                if results:
                    return {"provider": "duckduckgo-html", "query": clean_q, "results": results}
        except Exception as e:
            logger.debug(f"DuckDuckGo HTML search failed: {e}")

        # 4. Wikipedia API fallback so informational queries still return grounded results
        try:
            wiki_resp = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": clean_q,
                    "utf8": 1,
                    "format": "json",
                    "srlimit": k,
                },
            )
            wiki_resp.raise_for_status()
            search_hits = wiki_resp.json().get("query", {}).get("search", [])
            if search_hits:
                return {
                    "provider": "wikipedia-fallback",
                    "query": clean_q,
                    "results": [
                        {
                            "title": hit.get("title", ""),
                            "url": f"https://en.wikipedia.org/wiki/{quote_plus(hit.get('title', '').replace(' ', '_'))}",
                            "snippet": _strip_html_tags(hit.get("snippet", "")),
                        }
                        for hit in search_hits[:k]
                    ],
                }
        except Exception as e:
            logger.debug(f"Wikipedia search fallback failed: {e}")

    return {"query": clean_q, "results": [], "note": "No web results found for this query."}


async def search_web_async(query: str, max_results: int = 5) -> str:
    res = await _search_web_async(query=query, max_results=max_results)
    return json.dumps(res, ensure_ascii=False, indent=2)


def search_web(query: str, max_results: int = 5) -> str:
    return asyncio.run(search_web_async(query=query, max_results=max_results))


# =====================================================================
# 4. Webpage Reader Tool (Jina Reader + HTTP HTML Fallback)
# =====================================================================


class ReadWebpageInput(BaseModel):
    """Input schema for reading the full text/Markdown content of a webpage URL."""

    url: str = Field(
        description="Full HTTP/HTTPS URL of the webpage, article, or documentation page to read (e.g., 'https://example.com/article')."
    )
    max_chars: int = Field(
        default=8000,
        ge=500,
        le=25000,
        description="Maximum number of characters to return from the page (default: 8000).",
    )


async def read_webpage_async(url: str, max_chars: int = 8000) -> str:
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url
    limit = max(500, min(25000, int(max_chars or 8000)))

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "text/plain, text/markdown, text/html;q=0.9",
    }

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
        # 1. Try Jina Reader for clean Markdown extraction
        try:
            jina_url = f"https://r.jina.ai/{clean_url}"
            resp = await client.get(jina_url)
            if resp.status_code == 200 and len(resp.text.strip()) > 80:
                text = resp.text.strip()
                truncated = len(text) > limit
                return json.dumps(
                    {
                        "url": clean_url,
                        "extractor": "jina-reader",
                        "truncated": truncated,
                        "content": text[:limit],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
        except Exception as e:
            logger.debug(f"Jina reader fallback to direct HTTP fetch for '{clean_url}': {e}")

        # 2. Direct HTTP fetch + HTML text extraction fallback
        try:
            resp = await client.get(clean_url)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            raw_text = resp.text
            if "html" in ctype or "<html" in raw_text[:500].lower():
                title_match = re.search(r"<title[^>]*>([\s\S]*?)</title>", raw_text, re.IGNORECASE)
                page_title = _strip_html_tags(title_match.group(1)) if title_match else ""
                extracted = _strip_html_tags(raw_text)
            else:
                page_title = ""
                extracted = raw_text.strip()

            truncated = len(extracted) > limit
            return json.dumps(
                {
                    "url": clean_url,
                    "title": page_title,
                    "extractor": "direct-http",
                    "truncated": truncated,
                    "content": extracted[:limit],
                },
                ensure_ascii=False,
                indent=2,
            )
        except Exception as e:
            return json.dumps(
                {"url": clean_url, "error": f"Failed to read webpage: {str(e)}"},
                ensure_ascii=False,
            )


def read_webpage(url: str, max_chars: int = 8000) -> str:
    return asyncio.run(read_webpage_async(url=url, max_chars=max_chars))


# =====================================================================
# 5. YouTube Transcript & Metadata Tool
# =====================================================================


class YouTubeTranscriptInput(BaseModel):
    """Input schema for extracting transcript/captions from a YouTube video."""

    video_url_or_id: str = Field(
        description="YouTube video URL (e.g., 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' or 'https://youtu.be/...') or 11-character video ID."
    )
    languages: str = Field(
        default="vi,en",
        description="Comma-separated preferred subtitle language codes (default: 'vi,en').",
    )


def _extract_youtube_id(url_or_id: str) -> str:
    s = (url_or_id or "").strip()
    patterns = [
        r"(?:v=|\/v\/|youtu\.be\/|\/embed\/|\/shorts\/)([A-Za-z0-9_-]{11})",
        r"^([A-Za-z0-9_-]{11})$",
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if m:
            return m.group(1)
    return s


async def get_youtube_transcript_async(video_url_or_id: str, languages: str = "vi,en") -> str:
    vid = _extract_youtube_id(video_url_or_id)
    lang_list = [lang.strip() for lang in (languages or "vi,en").split(",") if lang.strip()] or ["vi", "en"]

    # 1. Try youtube_transcript_api if available
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore

        def _fetch_yt_api():
            if hasattr(YouTubeTranscriptApi, "get_transcript"):
                return YouTubeTranscriptApi.get_transcript(vid, languages=lang_list)
            api = YouTubeTranscriptApi()
            return api.fetch(vid, languages=lang_list).to_raw_data()

        segments = await asyncio.to_thread(_fetch_yt_api)
        full_text = " ".join(seg.get("text", "") for seg in segments if isinstance(seg, dict))
        return json.dumps(
            {
                "video_id": vid,
                "url": f"https://www.youtube.com/watch?v={vid}",
                "segment_count": len(segments),
                "transcript": full_text[:15000],
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as e:
        logger.debug(f"youtube_transcript_api not used for '{vid}': {e}")

    # 2. Fallback: Fetch caption tracks + video metadata directly from YouTube watch page / oEmbed
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,vi;q=0.8",
    }
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
        title = ""
        author = ""
        try:
            oembed = await client.get(
                "https://www.youtube.com/oembed",
                params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"},
            )
            if oembed.status_code == 200:
                odata = oembed.json()
                title = odata.get("title", "")
                author = odata.get("author_name", "")
        except Exception:
            pass

        try:
            watch_resp = await client.get(f"https://www.youtube.com/watch?v={vid}")
            html_text = watch_resp.text
            m_tracks = re.search(r'"captionTracks":(\[.*?\])', html_text)
            if m_tracks:
                tracks = json.loads(m_tracks.group(1))
                chosen_url = None
                for pref in lang_list:
                    for tr in tracks:
                        if tr.get("languageCode", "").startswith(pref):
                            chosen_url = tr.get("baseUrl")
                            break
                    if chosen_url:
                        break
                if not chosen_url and tracks:
                    chosen_url = tracks[0].get("baseUrl")

                if chosen_url:
                    cap_resp = await client.get(chosen_url)
                    lines = re.findall(r"<text[^>]*>([\s\S]*?)</text>", cap_resp.text)
                    cleaned_lines = [html.unescape(_strip_html_tags(line)) for line in lines]
                    transcript_str = " ".join(cleaned_lines).strip()
                    if transcript_str:
                        return json.dumps(
                            {
                                "video_id": vid,
                                "title": title,
                                "author": author,
                                "url": f"https://www.youtube.com/watch?v={vid}",
                                "transcript": transcript_str[:15000],
                            },
                            ensure_ascii=False,
                            indent=2,
                        )

            desc_match = re.search(r'"shortDescription":"((?:\\.|[^"\\])*)"', html_text)
            short_desc = desc_match.group(1).encode("utf-8").decode("unicode_escape", errors="replace") if desc_match else ""
            return json.dumps(
                {
                    "video_id": vid,
                    "title": title,
                    "author": author,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "description": short_desc[:4000],
                    "note": "Closed captions were not available; returned video metadata and description.",
                },
                ensure_ascii=False,
                indent=2,
            )
        except Exception as e:
            return json.dumps(
                {
                    "video_id": vid,
                    "title": title,
                    "author": author,
                    "error": f"Could not extract YouTube transcript: {str(e)}",
                },
                ensure_ascii=False,
            )


def get_youtube_transcript(video_url_or_id: str, languages: str = "vi,en") -> str:
    return asyncio.run(get_youtube_transcript_async(video_url_or_id=video_url_or_id, languages=languages))


# =====================================================================
# 6. Safe Sandboxed Python Calculator & Evaluator
# =====================================================================


class PythonCalculatorInput(BaseModel):
    """Input schema for executing safe Python math, date arithmetic, or data calculations."""

    expression_or_code: str = Field(
        description=(
            "Mathematical expression or short Python snippet using safe modules (`math`, `statistics`, `datetime`, "
            "`decimal`, `fractions`, `json`, `re`). Assign final result to `result` or provide a single expression."
        )
    )


_FORBIDDEN_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Raise,
    ast.Delete,
)

_SAFE_BUILTINS: Dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bin": bin,
    "bool": bool,
    "chr": chr,
    "dict": dict,
    "divmod": divmod,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "format": format,
    "frozenset": frozenset,
    "hex": hex,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "oct": oct,
    "ord": ord,
    "pow": pow,
    "print": print,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "slice": slice,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "True": True,
    "False": False,
    "None": None,
}


def _validate_safe_ast(tree: ast.AST) -> None:
    for node in ast.walk(tree):
        if isinstance(node, _FORBIDDEN_AST_NODES):
            raise ValueError(f"Disallowed syntax in calculator sandbox: {type(node).__name__}")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError("Access to private/dunder attributes is prohibited in sandbox.")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise ValueError("Access to private/dunder identifiers is prohibited in sandbox.")


def python_calculator(expression_or_code: str) -> str:
    """Execute a safe mathematical or Python calculation and return the result."""
    code = (expression_or_code or "").strip()
    if not code:
        return json.dumps({"error": "Empty expression provided."})

    # Strip accidental markdown code fences
    if code.startswith("```"):
        code = re.sub(r"^```(?:python|py)?\s*", "", code)
        code = re.sub(r"\s*```$", "", code).strip()

    try:
        parsed = ast.parse(code, mode="exec")
        _validate_safe_ast(parsed)

        captured_prints: List[str] = []

        def _safe_print(*args: Any, **kwargs: Any) -> None:
            sep = kwargs.get("sep", " ")
            captured_prints.append(sep.join(str(a) for a in args))

        env: Dict[str, Any] = {
            "__builtins__": {**_SAFE_BUILTINS, "print": _safe_print},
            "math": math,
            "statistics": statistics,
            "datetime": dt,
            "dt": dt,
            "Decimal": decimal.Decimal,
            "Fraction": fractions.Fraction,
            "json": json,
            "re": re,
        }
        local_ns: Dict[str, Any] = {}

        # If the last statement is an expression, evaluate and return its value automatically
        if parsed.body and isinstance(parsed.body[-1], ast.Expr):
            last_expr = parsed.body.pop()
            if parsed.body:
                exec(compile(parsed, "<calculator>", "exec"), env, local_ns)
            merged = {**env, **local_ns}
            val = eval(compile(ast.Expression(last_expr.value), "<calculator>", "eval"), merged, local_ns)
        else:
            exec(compile(parsed, "<calculator>", "exec"), env, local_ns)
            val = local_ns.get("result", local_ns.get("ans", local_ns.get("output")))

        return json.dumps(
            {
                "expression": code,
                "result": val if isinstance(val, (int, float, str, bool, list, dict, type(None))) else str(val),
                "printed_output": "\n".join(captured_prints) if captured_prints else None,
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as e:
        return json.dumps({"expression": code, "error": f"Calculation error: {str(e)}"}, ensure_ascii=False)


async def python_calculator_async(expression_or_code: str) -> str:
    return await asyncio.to_thread(python_calculator, expression_or_code)


# =====================================================================
# 7. Persistent User Memory Tools (PostgreSQL UUIDv7)
# =====================================================================


class SaveMemoryInput(BaseModel):
    """Input schema for saving a long-term memory about the user."""

    content: str = Field(
        description=(
            "Concise, self-contained fact, preference, ongoing project detail, or personal note about the user "
            "(e.g., 'User prefers Python and FastAPI for backend projects', 'User is building a Daily AI Agent')."
        )
    )
    category: str = Field(
        default="fact",
        description="Memory category: 'preference', 'fact', 'project', 'contact', or 'note'.",
    )
    importance: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Importance score from 1 (minor note) to 5 (core user identity/preference).",
    )


class SearchMemoriesInput(BaseModel):
    """Input schema for searching persistent user memories."""

    query: Optional[str] = Field(
        default=None,
        description="Optional keyword or phrase to search in saved memories. Leave empty to list top memories.",
    )
    category: Optional[str] = Field(
        default=None,
        description="Optional category filter: 'preference', 'fact', 'project', 'contact', or 'note'.",
    )
    limit: int = Field(default=15, ge=1, le=50, description="Maximum number of memories to return.")


class DeleteMemoryInput(BaseModel):
    """Input schema for deleting a persistent user memory by ID."""

    memory_id: str = Field(description="Exact UUIDv7 `id` of the memory to delete.")


def _extract_user_id(config: Optional[RunnableConfig]) -> Optional[str]:
    if config and isinstance(config, dict):
        uid = config.get("configurable", {}).get("user_id")
        if uid and str(uid).strip():
            return str(uid).strip()
    return None


def save_memory_tool_fn(
    content: str,
    category: str = "fact",
    importance: int = 3,
    config: Optional[RunnableConfig] = None,
) -> str:
    try:
        uid = _extract_user_id(config)
        rec = save_user_memory(content=content, category=category, importance=importance, user_id=uid)
        return json.dumps({"status": "saved", "memory": rec}, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": f"Failed to save memory: {str(e)}"}, ensure_ascii=False)


async def save_memory_tool_async(
    content: str,
    category: str = "fact",
    importance: int = 3,
    config: Optional[RunnableConfig] = None,
) -> str:
    return await asyncio.to_thread(save_memory_tool_fn, content, category, importance, config)


def search_memories_tool_fn(
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 15,
    config: Optional[RunnableConfig] = None,
) -> str:
    uid = _extract_user_id(config)
    memories = search_user_memories(query=query, category=category, limit=limit, user_id=uid)
    return json.dumps(
        {"count": len(memories), "memories": memories},
        ensure_ascii=False,
        indent=2,
    )


async def search_memories_tool_async(
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 15,
    config: Optional[RunnableConfig] = None,
) -> str:
    return await asyncio.to_thread(search_memories_tool_fn, query, category, limit, config)


def delete_memory_tool_fn(
    memory_id: str,
    config: Optional[RunnableConfig] = None,
) -> str:
    uid = _extract_user_id(config)
    deleted = delete_user_memory(memory_id=memory_id, user_id=uid)
    return json.dumps({"deleted": deleted, "memory_id": memory_id}, ensure_ascii=False)


async def delete_memory_tool_async(
    memory_id: str,
    config: Optional[RunnableConfig] = None,
) -> str:
    return await asyncio.to_thread(delete_memory_tool_fn, memory_id, config)


# =====================================================================
# 8. Personal Daily Task Manager Tool
# =====================================================================


class ManageDailyTasksInput(BaseModel):
    """Input schema for managing personal daily tasks, to-dos, and reminders."""

    action: str = Field(
        default="list",
        description="Action to perform: 'list', 'add', 'update', 'complete', or 'delete'.",
    )
    title: Optional[str] = Field(
        default=None,
        description="Task title (required when `action='add'`, optional when `action='update'`).",
    )
    description: Optional[str] = Field(
        default=None,
        description="Optional detailed notes or context for the task.",
    )
    task_id: Optional[str] = Field(
        default=None,
        description="UUIDv7 `id` of the task (required for 'update', 'complete', or 'delete').",
    )
    status: Optional[str] = Field(
        default=None,
        description="Task status: 'todo', 'in_progress', or 'done'. Also used as an optional filter when `action='list'`.",
    )
    priority: str = Field(
        default="medium",
        description="Task priority: 'low', 'medium', or 'high' (default: 'medium').",
    )
    due_date: Optional[str] = Field(
        default=None,
        description="Optional due date or time (e.g., '2026-11-05 16:00', 'Tomorrow 9am').",
    )


def manage_daily_tasks_fn(
    action: str = "list",
    title: Optional[str] = None,
    description: Optional[str] = None,
    task_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: str = "medium",
    due_date: Optional[str] = None,
    config: Optional[RunnableConfig] = None,
) -> str:
    try:
        uid = _extract_user_id(config)
        res = manage_task(
            action=action,
            title=title,
            description=description,
            task_id=task_id,
            status=status,
            priority=priority,
            due_date=due_date,
            user_id=uid,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


async def manage_daily_tasks_async(
    action: str = "list",
    title: Optional[str] = None,
    description: Optional[str] = None,
    task_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: str = "medium",
    due_date: Optional[str] = None,
    config: Optional[RunnableConfig] = None,
) -> str:
    return await asyncio.to_thread(
        manage_daily_tasks_fn,
        action,
        title,
        description,
        task_id,
        status,
        priority,
        due_date,
        config,
    )


# =====================================================================
# 9. Daily Briefing Aggregator Tool
# =====================================================================


class DailyBriefingInput(BaseModel):
    """Input schema for generating a comprehensive daily briefing."""

    city: str = Field(
        default="Ho Chi Minh City",
        description="City for the live weather forecast in the daily briefing (default: 'Ho Chi Minh City').",
    )
    timezone_str: str = Field(
        default="Asia/Ho_Chi_Minh",
        description="Timezone for the current date and schedule (default: 'Asia/Ho_Chi_Minh').",
    )


async def generate_daily_briefing_async(
    city: str = "Ho Chi Minh City",
    timezone_str: str = "Asia/Ho_Chi_Minh",
    config: Optional[RunnableConfig] = None,
) -> str:
    uid = _extract_user_id(config)
    time_info = json.loads(get_current_time(timezone_str=timezone_str))
    weather_info = await _fetch_weather_async(city=city)
    tasks = await asyncio.to_thread(list_active_tasks, None, 25, uid)
    pending_tasks = [t for t in tasks if t.get("status") in ("todo", "in_progress")]
    completed_tasks = [t for t in tasks if t.get("status") == "done"]
    memories = await asyncio.to_thread(search_user_memories, None, None, 10, uid)

    briefing = {
        "current_time": time_info,
        "weather": weather_info,
        "tasks_summary": {
            "pending_count": len(pending_tasks),
            "completed_count": len(completed_tasks),
            "pending_tasks": pending_tasks,
        },
        "user_memories": memories,
    }
    return json.dumps(briefing, ensure_ascii=False, indent=2)


def generate_daily_briefing(
    city: str = "Ho Chi Minh City",
    timezone_str: str = "Asia/Ho_Chi_Minh",
    config: Optional[RunnableConfig] = None,
) -> str:
    return asyncio.run(generate_daily_briefing_async(city=city, timezone_str=timezone_str, config=config))


# =====================================================================
# Factory to Export All Daily Agent Tools
# =====================================================================


def get_daily_agent_tools() -> List[StructuredTool]:
    """Return the complete suite of Daily Personal Agent tools."""
    return [
        StructuredTool.from_function(
            func=get_current_time,
            coroutine=get_current_time_async,
            name="get_current_time",
            description=(
                "Get the current date, time, day of week, week number, and ISO timestamp in any timezone "
                "(defaults to 'Asia/Ho_Chi_Minh'). Use whenever the user asks about the time, date, or schedule."
            ),
            args_schema=GetCurrentTimeInput,
        ),
        StructuredTool.from_function(
            func=get_weather,
            coroutine=get_weather_async,
            name="get_weather",
            description=(
                "Get live weather conditions (temperature, feels-like, humidity, wind) and 3-day forecast for any city. "
                "Works out-of-the-box with Open-Meteo or WeatherAPI."
            ),
            args_schema=GetWeatherInput,
        ),
        StructuredTool.from_function(
            func=search_web,
            coroutine=search_web_async,
            name="search_web",
            description=(
                "Search the live web for current events, news, real-time facts, technical documentation, or external information. "
                "Do NOT use for general knowledge you already know or for searching uploaded workspace files."
            ),
            args_schema=SearchWebInput,
        ),
        StructuredTool.from_function(
            func=read_webpage,
            coroutine=read_webpage_async,
            name="read_webpage",
            description=(
                "Fetch and read the clean Markdown/text content of any HTTP/HTTPS webpage or article URL shared by the user "
                "or discovered via `search_web`."
            ),
            args_schema=ReadWebpageInput,
        ),
        StructuredTool.from_function(
            func=get_youtube_transcript,
            coroutine=get_youtube_transcript_async,
            name="get_youtube_transcript",
            description=(
                "Extract the transcript/subtitles and video metadata from a YouTube video URL or 11-character video ID "
                "to summarize or answer questions about the video."
            ),
            args_schema=YouTubeTranscriptInput,
        ),
        StructuredTool.from_function(
            func=python_calculator,
            coroutine=python_calculator_async,
            name="python_calculator",
            description=(
                "Execute safe Python math, financial calculations, unit conversions, date arithmetic, or statistical analysis "
                "using `math`, `statistics`, `datetime`, `Decimal`, `Fraction`, `json`, and `re`."
            ),
            args_schema=PythonCalculatorInput,
        ),
        StructuredTool.from_function(
            func=save_memory_tool_fn,
            coroutine=save_memory_tool_async,
            name="save_memory",
            description=(
                "Save an important long-term fact, user preference, ongoing project detail, or personal note to persistent memory "
                "so you remember it across future conversations. Call proactively when the user shares lasting personal info or says 'Remember that...'."
            ),
            args_schema=SaveMemoryInput,
        ),
        StructuredTool.from_function(
            func=search_memories_tool_fn,
            coroutine=search_memories_tool_async,
            name="search_memories",
            description=(
                "Search or list saved persistent user memories (preferences, facts, projects, contacts, notes) from PostgreSQL."
            ),
            args_schema=SearchMemoriesInput,
        ),
        StructuredTool.from_function(
            func=delete_memory_tool_fn,
            coroutine=delete_memory_tool_async,
            name="delete_memory",
            description="Delete an outdated or incorrect persistent user memory by its UUIDv7 `memory_id`.",
            args_schema=DeleteMemoryInput,
        ),
        StructuredTool.from_function(
            func=manage_daily_tasks_fn,
            coroutine=manage_daily_tasks_async,
            name="manage_daily_tasks",
            description=(
                "Manage the user's personal daily tasks, to-do list, and reminders (`action` in ['list', 'add', 'update', 'complete', 'delete'])."
            ),
            args_schema=ManageDailyTasksInput,
        ),
        StructuredTool.from_function(
            func=generate_daily_briefing,
            coroutine=generate_daily_briefing_async,
            name="generate_daily_briefing",
            description=(
                "Compile a complete Morning/Daily Briefing in one call: current local date/time, live weather + 3-day forecast, "
                "pending daily tasks/reminders, and saved user memories."
            ),
            args_schema=DailyBriefingInput,
        ),
    ]
