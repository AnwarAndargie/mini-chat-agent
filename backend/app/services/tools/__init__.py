"""Tool backends: Tavily web search and the Google News & Trends MCP server."""

from app.services.tools.google_trends_mcp import get_google_trends_async, is_mcp_available
from app.services.tools.tavily import is_tavily_available, search_tavily

__all__ = [
    "get_google_trends_async",
    "is_mcp_available",
    "is_tavily_available",
    "search_tavily",
]
