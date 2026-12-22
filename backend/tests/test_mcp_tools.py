"""MCP integration: discovery and calls through the real mcp SDK against an in-process server."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from mcp import Client

from app.services.agent.tools import news
from app.services.tools.mcp_client import McpConnection, McpToolError, mcp_endpoint
from tests.mcp_fakes import ARTICLE, UnreachableClient, connection_to, fake_news_server


@pytest.fixture(autouse=True)
def _quiet_mcp_server_logs():
    # The in-process server logs a traceback for every tool error; the tests expect errors.
    logging.getLogger("mcp").setLevel(logging.CRITICAL)


@pytest.fixture
def calls() -> list[tuple[str, dict[str, Any]]]:
    return []


async def test_only_adapted_tools_the_server_advertises_are_offered(calls):
    tools = await news.discover_news_tools(connection_to(fake_news_server(calls)))

    # The fake server has no location/topic tools and an extra get_weather tool.
    assert sorted(t.name for t in tools) == ["get_news_by_keyword", "get_top_news", "get_trending_terms"]


async def test_trends_call_normalizes_input_and_returns_cited_sources(calls):
    tools = {t.name: t for t in await news.discover_news_tools(connection_to(fake_news_server(calls)))}

    output = await tools["get_trending_terms"].call({"geo": "United Kingdom"})

    assert calls == [("get_trending_terms", {"geo": "GB", "full_data": True})]
    assert not output.is_error
    assert output.content.splitlines()[0] == "1. cup final (500K+ searches)"
    assert "related: penalties, highlights" in output.content
    assert [s.url for s in output.sources] == [ARTICLE["url"]]
    assert output.sources[0].publisher == "BBC"
    assert [t.to_dict() for t in output.trends] == [
        {"term": "cup final", "volume": 500_000},
        {"term": "snow", "volume": 100_000},
    ]


async def test_news_call_requests_light_fetch_and_numbers_articles(calls):
    tools = {t.name: t for t in await news.discover_news_tools(connection_to(fake_news_server(calls)))}

    output = await tools["get_news_by_keyword"].call({"keyword": "cup final", "max_results": 3})

    assert calls == [
        ("get_news_by_keyword", {"keyword": "cup final", "period": 7, "max_results": 3, "summarize": False})
    ]
    assert output.content.startswith("[1] Cup final ends in penalties (bbc.co.uk, 2026-12-16)")
    assert output.sources[0].published == "2026-12-16T21:00:00"


async def test_server_error_becomes_an_observation(calls):
    tools = {t.name: t for t in await news.discover_news_tools(connection_to(fake_news_server(calls, broken=True)))}

    output = await tools["get_top_news"].call({})

    assert output.is_error
    assert "temporarily unavailable" in output.content


async def test_call_tool_raises_on_tool_error(calls):
    with pytest.raises(McpToolError, match="returned an error"):
        await connection_to(fake_news_server(calls, broken=True)).call_tool("get_top_news", {})


async def test_unreachable_server_offers_no_tools_and_caches_the_failure():
    attempts = []

    def factory():
        attempts.append(1)
        return UnreachableClient()

    connection = McpConnection(factory)

    assert await news.discover_news_tools(connection) == []
    assert await connection.list_tools() == {}
    assert len(attempts) == 1  # the failed probe is cached briefly

    connection.invalidate()
    await connection.list_tools()
    assert len(attempts) == 2


async def test_successful_listing_is_cached(calls):
    server = fake_news_server(calls)
    opened = []

    def factory() -> Client:
        opened.append(1)
        return Client(server)

    connection = McpConnection(factory)
    await connection.list_tools()
    await connection.list_tools()

    assert len(opened) == 1


@pytest.mark.parametrize(
    ("base_url", "endpoint"),
    [
        ("http://google-trends-mcp:8080", "http://google-trends-mcp:8080/mcp/"),
        ("https://mcp.example.com/", "https://mcp.example.com/mcp/"),
        ("stringer-mcp:8080", "http://stringer-mcp:8080/mcp/"),  # a private service's host:port
        ("  ", ""),
    ],
)
def test_mcp_endpoint(base_url: str, endpoint: str):
    assert mcp_endpoint(base_url) == endpoint
