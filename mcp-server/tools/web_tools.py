"""Agent tools for Web Search, Webpage Markdown Reader, YouTube Transcript, Weather, and Time."""

import asyncio
import datetime as dt
import html
import json
import logging
import os
import re
from typing import Any, Dict, Optional
from urllib.parse import quote_plus, unquote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from pydantic import BaseModel, Field

logger = logging.getLogger("BE.agent.tools.web_tools")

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
# 3. Web Search Tool (Brave + Tavily + DuckDuckGo + Wikipedia Fallback)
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
    provider: str = Field(
        default="auto",
        description=(
            "Search provider to prioritize: 'auto' (tries Brave/Tavily API if key configured -> DuckDuckGo -> Wikipedia), "
            "'brave', 'tavily', 'duckduckgo', or 'wikipedia'. Defaults to 'auto'."
        ),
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


async def _search_brave_async(clean_q: str, k: int, brave_key: str) -> Optional[Dict[str, Any]]:
    """Search the web using the official Brave Search API."""
    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "X-Subscription-Token": brave_key,
    }
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
        resp = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": clean_q, "count": k},
        )
        resp.raise_for_status()
        data = resp.json()
        raw_results = data.get("web", {}).get("results", [])
        results = [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("description", ""),
            }
            for item in raw_results[:k]
        ]
        if results:
            return {
                "provider": "brave",
                "query": clean_q,
                "results": results,
            }
    return None


async def _search_tavily_async(clean_q: str, k: int, tavily_key: str) -> Optional[Dict[str, Any]]:
    """Search the web using the Tavily Search API."""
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
    return None


async def _search_duckduckgo_async(clean_q: str, k: int) -> Optional[Dict[str, Any]]:
    """Search the web using DuckDuckGo (via duckduckgo_search library or zero-key HTML scrape)."""
    # 1. Try duckduckgo_search / ddgs package if installed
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

    # 2. Zero-dependency DuckDuckGo HTML scraping fallback via httpx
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

    return None


async def _search_wikipedia_async(clean_q: str, k: int) -> Optional[Dict[str, Any]]:
    """Search Wikipedia as a zero-key knowledge fallback."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
    }
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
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
    return None


async def _search_web_async(
    query: str, max_results: int = 5, provider: str = "auto"
) -> Dict[str, Any]:
    clean_q = (query or "").strip()
    if not clean_q:
        return {"error": "Search query cannot be empty."}
    k = max(1, min(10, int(max_results or 5)))
    prov = (provider or "auto").strip().lower()

    brave_key = (os.getenv("BRAVE_SEARCH_API_KEY", "").strip() or os.getenv("BRAVE_API_KEY", "").strip())
    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()

    # Path 1: Explicit provider selection
    if prov == "brave":
        if not brave_key:
            return {
                "error": "Brave Search API key not configured. Set BRAVE_SEARCH_API_KEY or BRAVE_API_KEY in .env (free 2,000 queries/month at https://brave.com/search/api)."
            }
        try:
            b_res = await _search_brave_async(clean_q, k, brave_key)
            if b_res:
                return b_res
        except Exception as e:
            return {"error": f"Brave search failed: {str(e)}"}
        return {"query": clean_q, "results": [], "note": f"Brave search returned no results for '{clean_q}'."}

    if prov == "tavily":
        if not tavily_key:
            return {"error": "Tavily Search API key not configured. Set TAVILY_API_KEY in .env."}
        try:
            t_res = await _search_tavily_async(clean_q, k, tavily_key)
            if t_res:
                return t_res
        except Exception as e:
            return {"error": f"Tavily search failed: {str(e)}"}
        return {"query": clean_q, "results": [], "note": f"Tavily search returned no results for '{clean_q}'."}

    if prov in ("ddg", "duckduckgo"):
        d_res = await _search_duckduckgo_async(clean_q, k)
        if d_res:
            return d_res
        return {"query": clean_q, "results": [], "note": f"DuckDuckGo returned no results for '{clean_q}'."}

    if prov == "wikipedia":
        w_res = await _search_wikipedia_async(clean_q, k)
        if w_res:
            return w_res
        return {"query": clean_q, "results": [], "note": f"Wikipedia returned no results for '{clean_q}'."}

    # Path 2: Auto fallback chain
    # Tier 1: Brave Search if key configured
    if brave_key:
        try:
            b_res = await _search_brave_async(clean_q, k, brave_key)
            if b_res and b_res.get("results"):
                return b_res
        except Exception as e:
            logger.warning(f"Brave search failed, falling back: {e}")

    # Tier 2: Tavily if key configured
    if tavily_key:
        try:
            t_res = await _search_tavily_async(clean_q, k, tavily_key)
            if t_res and t_res.get("results"):
                return t_res
        except Exception as e:
            logger.warning(f"Tavily search failed, falling back to DuckDuckGo: {e}")

    # Tier 3: DuckDuckGo (free library or HTML scrape)
    d_res = await _search_duckduckgo_async(clean_q, k)
    if d_res and d_res.get("results"):
        return d_res

    # Tier 4: Wikipedia fallback
    w_res = await _search_wikipedia_async(clean_q, k)
    if w_res and w_res.get("results"):
        return w_res

    return {"query": clean_q, "results": [], "note": "No web results found for this query."}


async def search_web_async(query: str, max_results: int = 5, provider: str = "auto") -> str:
    res = await _search_web_async(query=query, max_results=max_results, provider=provider)
    return json.dumps(res, ensure_ascii=False, indent=2)


def search_web(query: str, max_results: int = 5, provider: str = "auto") -> str:
    return asyncio.run(search_web_async(query=query, max_results=max_results, provider=provider))


# =====================================================================
# 4. Webpage Reader Tool (Crawl4AI + Jina Reader + HTTP HTML Fallback)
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
    extractor: str = Field(
        default="auto",
        description=(
            "Extraction engine to use: 'auto' (tries Crawl4AI -> Jina Reader -> HTTP parser), "
            "'crawl4ai' (headless browser with dynamic JS rendering), 'jina' (Jina Reader Markdown), "
            "or 'http' (direct HTTP GET). Defaults to 'auto'."
        ),
    )


async def _fetch_with_crawl4ai(clean_url: str, limit: int) -> Optional[Dict[str, Any]]:
    """Extract webpage Markdown using Crawl4AI (remote REST service or local AsyncWebCrawler)."""
    # 1. Check for remote/containerized Crawl4AI service (e.g., CRAWL4AI_API_URL=http://crawl4ai:11235)
    crawl4ai_service_url = os.getenv("CRAWL4AI_API_URL", "").strip().rstrip("/")
    if crawl4ai_service_url:
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"{crawl4ai_service_url}/crawl",
                    json={"urls": [clean_url], "priority": 10},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    res_list = data if isinstance(data, list) else data.get("results", [data])
                    if res_list:
                        item = res_list[0]
                        content = (item.get("markdown") or item.get("content") or "").strip()
                        if content:
                            title = ""
                            if isinstance(item.get("metadata"), dict):
                                title = item.get("metadata", {}).get("title") or ""
                            return {
                                "url": clean_url,
                                "title": title,
                                "extractor": "crawl4ai-service",
                                "truncated": len(content) > limit,
                                "content": content[:limit],
                            }
        except Exception as e:
            logger.debug(f"Crawl4AI service fetch failed for '{clean_url}': {e}")

    # 2. Local AsyncWebCrawler from crawl4ai library
    try:
        os.environ.setdefault("CRAWL4AI_NO_CLOUD_NOTICE", "1")
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig  # type: ignore

        browser_cfg = BrowserConfig(headless=True, verbose=False)
        run_cfg = CrawlerRunConfig()
        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            result = await crawler.arun(url=clean_url, config=run_cfg)
            if result and getattr(result, "success", False):
                raw_md = getattr(result, "markdown", "")
                if hasattr(raw_md, "raw_markdown"):
                    content = raw_md.raw_markdown or str(raw_md)
                else:
                    content = str(raw_md or "")
                content = content.strip()
                if content:
                    page_title = ""
                    meta = getattr(result, "metadata", None)
                    if isinstance(meta, dict):
                        page_title = meta.get("title") or ""
                    return {
                        "url": clean_url,
                        "title": page_title,
                        "extractor": "crawl4ai",
                        "truncated": len(content) > limit,
                        "content": content[:limit],
                    }
    except Exception as e:
        logger.debug(f"Local Crawl4AI extraction failed for '{clean_url}': {e}")

    return None


async def _fetch_with_jina_reader(clean_url: str, limit: int, headers: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Extract webpage Markdown using Jina Reader (r.jina.ai)."""
    jina_url = f"https://r.jina.ai/{clean_url}"
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
            resp = await client.get(jina_url)
            if resp.status_code == 200 and len(resp.text.strip()) > 20:
                text = resp.text.strip()
                return {
                    "url": clean_url,
                    "extractor": "jina-reader",
                    "truncated": len(text) > limit,
                    "content": text[:limit],
                }
    except Exception as e:
        logger.debug(f"Jina reader failed for '{clean_url}': {e}")
    return None


async def _fetch_with_direct_http(clean_url: str, limit: int, headers: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Fetch webpage directly via HTTP GET and strip HTML tags."""
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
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

            return {
                "url": clean_url,
                "title": page_title,
                "extractor": "direct-http",
                "truncated": len(extracted) > limit,
                "content": extracted[:limit],
            }
    except Exception as e:
        logger.debug(f"Direct HTTP fetch failed for '{clean_url}': {e}")
    return None


async def read_webpage_async(url: str, max_chars: int = 8000, extractor: str = "auto") -> str:
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url
    limit = max(500, min(25000, int(max_chars or 8000)))
    eng = (extractor or "auto").strip().lower()

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "text/plain, text/markdown, text/html;q=0.9",
    }

    # 1. Explicit extractor requests
    if eng == "crawl4ai":
        res = await _fetch_with_crawl4ai(clean_url, limit)
        if res:
            return json.dumps(res, ensure_ascii=False, indent=2)
        return json.dumps({"url": clean_url, "error": "Crawl4AI extraction failed or is not available."}, ensure_ascii=False)

    if eng == "jina":
        res = await _fetch_with_jina_reader(clean_url, limit, headers)
        if res:
            return json.dumps(res, ensure_ascii=False, indent=2)
        return json.dumps({"url": clean_url, "error": "Jina Reader extraction failed."}, ensure_ascii=False)

    if eng == "http":
        res = await _fetch_with_direct_http(clean_url, limit, headers)
        if res:
            return json.dumps(res, ensure_ascii=False, indent=2)
        return json.dumps({"url": clean_url, "error": "Direct HTTP extraction failed."}, ensure_ascii=False)

    # 2. Auto fallback chain: Crawl4AI -> Jina Reader -> Direct HTTP
    c4ai_res = await _fetch_with_crawl4ai(clean_url, limit)
    if c4ai_res:
        return json.dumps(c4ai_res, ensure_ascii=False, indent=2)

    jina_res = await _fetch_with_jina_reader(clean_url, limit, headers)
    if jina_res:
        return json.dumps(jina_res, ensure_ascii=False, indent=2)

    http_res = await _fetch_with_direct_http(clean_url, limit, headers)
    if http_res:
        return json.dumps(http_res, ensure_ascii=False, indent=2)

    return json.dumps(
        {"url": clean_url, "error": f"Failed to read webpage '{clean_url}' via all extractors (Crawl4AI, Jina, HTTP)."},
        ensure_ascii=False,
    )


def read_webpage(url: str, max_chars: int = 8000, extractor: str = "auto") -> str:
    return asyncio.run(read_webpage_async(url=url, max_chars=max_chars, extractor=extractor))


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
            short_desc = (
                desc_match.group(1).encode("utf-8").decode("unicode_escape", errors="replace")
                if desc_match
                else ""
            )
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
