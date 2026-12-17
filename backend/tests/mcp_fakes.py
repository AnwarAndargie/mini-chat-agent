"""An in-process MCP server with the same tool names and result shapes as google-news-trends-mcp."""

from __future__ import annotations

from typing import Any

from mcp import Client
from mcp.server.mcpserver import MCPServer

from app.services.tools.mcp_client import McpConnection

ARTICLE = {
    "title": "Cup final ends in penalties",
    "url": "https://www.bbc.co.uk/sport/football/1",
    "publish_date": "2026-12-16T21:00:00",
}


def fake_news_server(calls: list[tuple[str, dict[str, Any]]], *, broken: bool = False) -> MCPServer:
    """A server that records every call. With broken=True every tool raises."""
    server = MCPServer("fake-google-news-trends")

    def record(name: str, **arguments: Any) -> None:
        calls.append((name, arguments))
        if broken:
            raise RuntimeError("upstream down")

    @server.tool()
    async def get_trending_terms(geo: str = "US", full_data: bool = False) -> list[dict[str, Any]]:
        """Google trends for a country."""
        record("get_trending_terms", geo=geo, full_data=full_data)
        return [
            {
                "keyword": "cup final",
                "volume": "500K+",
                "trend_keywords": ["penalties", "highlights"],
                "news": [{"title": ARTICLE["title"], "url": ARTICLE["url"], "source": "BBC"}],
            },
            {"keyword": "snow", "volume": "100K+"},
        ]

    @server.tool()
    async def get_news_by_keyword(
        keyword: str, period: int = 7, max_results: int = 10, full_data: bool = False, summarize: bool = True
    ) -> list[dict[str, Any]]:
        """News by keyword."""
        record("get_news_by_keyword", keyword=keyword, period=period, max_results=max_results, summarize=summarize)
        return [ARTICLE]

    @server.tool()
    async def get_top_news(
        period: int = 3, max_results: int = 10, full_data: bool = False, summarize: bool = True
    ) -> list[dict[str, Any]]:
        """Top news."""
        record("get_top_news", period=period, max_results=max_results)
        return [ARTICLE]

    @server.tool()
    async def get_weather(city: str) -> str:
        """A tool the backend has no adapter for."""
        return "sunny"

    return server


def connection_to(server: MCPServer) -> McpConnection:
    return McpConnection(lambda: Client(server))


class UnreachableClient:
    """Stands in for mcp.Client when the server is down."""

    async def __aenter__(self) -> UnreachableClient:
        raise ConnectionError("connection refused")

    async def __aexit__(self, *exc: object) -> None:
        return None
