"""Shared tool registry: input validation, formatting, enablement."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core import settings
from app.services.agent import tools
from app.services.agent.tools import TrendsInput, WebSearchInput


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("US", "US"),
        ("gb", "GB"),
        (" in ", "IN"),
        ("UK", "GB"),
        ("United Kingdom", "GB"),
        ("usa", "US"),
    ],
)
def test_trends_geo_is_normalized(raw: str, code: str):
    assert TrendsInput(geo=raw).geo == code


@pytest.mark.parametrize("raw", ["Narnia", "U5", "trends in UK", "U"])
def test_trends_geo_rejects_non_codes(raw: str):
    # Free text used to be parsed by taking the first two-letter word, so
    # "what's trending in UK" became IN (India). Inputs are now codes only.
    with pytest.raises(ValidationError):
        TrendsInput(geo=raw)


def test_trends_geo_defaults_to_us():
    assert TrendsInput().geo == "US"


def test_web_search_query_is_stripped_and_required():
    assert WebSearchInput(query="  ai news  ").query == "ai news"
    with pytest.raises(ValidationError):
        WebSearchInput(query="   ")


def test_format_search_result_with_answer_and_sources():
    out = tools.format_search_result(
        {
            "answer": "42",
            "results": [{"title": "Guide", "url": "https://x.test", "content": "deep thought"}],
        }
    )
    assert out.startswith("Answer: 42")
    assert "Guide (https://x.test): deep thought" in out


def test_format_search_result_error_and_empty():
    assert tools.format_search_result({"error": "quota"}) == "Search error: quota"
    assert tools.format_search_result({"results": []}) == "No search results found."


def test_format_trends_result():
    out = tools.format_trends_result({"trends": [{"keyword": "cup final", "volume": "500K+"}, "plain"]})
    assert out == "- cup final (volume: 500K+)\n- plain"
    assert tools.format_trends_result({"trends": []}) == "No trending terms returned."
    assert tools.format_trends_result({"error": "down"}) == "Trends error: down"


async def test_web_search_calls_tavily_with_validated_query(monkeypatch: pytest.MonkeyPatch):
    seen = {}

    def fake_search(query, **kwargs):
        seen["query"] = query
        seen.update(kwargs)
        return {"results": [{"title": "T", "url": "u", "content": "c"}]}

    monkeypatch.setattr(tools, "search_tavily", fake_search)
    out = await tools.WEB_SEARCH.call({"query": " latest AI news "})

    assert seen["query"] == "latest AI news"
    assert seen["include_answer"] is True
    assert "T (u): c" in out


async def test_trends_tool_reports_unavailable_service(monkeypatch: pytest.MonkeyPatch):
    async def boom(**kwargs):
        raise ConnectionError("mcp down")

    monkeypatch.setattr(tools, "get_google_trends_async", boom)
    out = await tools.TRENDS.call({"geo": "UK"})
    assert out.startswith("Trends error: The trends service is temporarily unavailable")


def test_tools_are_enabled_only_when_configured(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tavily_api_key", "")
    monkeypatch.setattr(settings, "mcp_url", "")
    assert tools.get_enabled_tools() == []

    monkeypatch.setattr(settings, "tavily_api_key", "key")
    monkeypatch.setattr(settings, "mcp_url", "http://mcp:8080")
    assert [t.name for t in tools.get_enabled_tools()] == ["tavily_web_search", "google_trends"]
