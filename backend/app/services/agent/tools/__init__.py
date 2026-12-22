"""
Agent tool registry: web search (Tavily) and Google News & Trends (MCP).

A tool is offered only when its backend is configured, and an MCP tool only
when the MCP server advertises it.
"""

from __future__ import annotations

from app.services.agent.tools.base import (
    AgentTool,
    Source,
    ToolInputError,
    ToolOutput,
    Trend,
    describe_validation_error,
    execute,
)
from app.services.agent.tools.news import discover_news_tools
from app.services.agent.tools.web_search import WEB_SEARCH, WEB_SEARCH_TOOL
from app.services.tools.mcp_client import get_mcp_connection
from app.services.tools.tavily import is_tavily_available

__all__ = [
    "WEB_SEARCH_TOOL",
    "AgentTool",
    "Source",
    "ToolInputError",
    "ToolOutput",
    "Trend",
    "describe_validation_error",
    "execute",
    "get_enabled_tools",
]


async def get_enabled_tools() -> list[AgentTool]:
    """Tools whose backends are configured and reachable."""
    tools: list[AgentTool] = []
    if is_tavily_available():
        tools.append(WEB_SEARCH)
    connection = get_mcp_connection()
    if connection is not None:
        tools.extend(await discover_news_tools(connection))
    return tools
