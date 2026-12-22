"""Tool layer: input validation, result formatting, execution, enablement."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core import settings
from app.services.agent import tools as registry
from app.services.agent.tools import AgentTool, ToolOutput, execute, web_search
from app.services.agent.tools.news import (
    NewsByKeywordInput,
    NewsByTopicInput,
    TrendingTermsInput,
    format_articles,
    format_trends,
    parse_volume,
)
from app.services.agent.tools.web_search import WebSearchInput, format_search_result
from tests.mcp_fakes import connection_to, fake_news_server


@pytest.mark.parametrize(
    ("raw", "code"),
    [("US", "US"), ("gb", "GB"), (" in ", "IN"), ("UK", "GB"), ("United Kingdom", "GB"), ("usa", "US")],
)
def test_trends_geo_is_normalized(raw: str, code: str):
    assert TrendingTermsInput(geo=raw).geo == code


@pytest.mark.parametrize("raw", ["Narnia", "U5", "trends in UK", "U"])
def test_trends_geo_rejects_non_codes(raw: str):
    # Free text used to be parsed by taking the first two-letter word, so
    # "what's trending in UK" became IN (India). Inputs are now codes only.
    with pytest.raises(ValidationError):
        TrendingTermsInput(geo=raw)


def test_news_inputs_are_bounded():
    assert NewsByKeywordInput(keyword="ai").max_results == 5
    with pytest.raises(ValidationError):
        NewsByKeywordInput(keyword="ai", max_results=50)
    with pytest.raises(ValidationError):
        NewsByKeywordInput(keyword="ai", period_days=90)


def test_news_topic_is_case_insensitive_and_closed():
    assert NewsByTopicInput(topic="technology").topic == "TECHNOLOGY"
    with pytest.raises(ValidationError):
        NewsByTopicInput(topic="gossip")


def test_web_search_query_is_stripped_and_required():
    assert WebSearchInput(query="  ai news  ").query == "ai news"
    with pytest.raises(ValidationError):
        WebSearchInput(query="   ")


def test_format_search_result_numbers_results_and_collects_sources():
    out = format_search_result(
        {
            "answer": "42",
            "results": [
                {"title": "Guide", "url": "https://www.x.test/a", "content": "deep thought"},
                {"title": "Dup", "url": "https://www.x.test/a", "content": "again"},
            ],
        }
    )
    assert out.content.startswith("Answer: 42")
    assert "[1] Guide (https://www.x.test/a): deep thought" in out.content
    assert [s.to_dict() for s in out.sources] == [
        {"title": "Guide", "url": "https://www.x.test/a", "publisher": "x.test"}
    ]


def test_format_search_result_error_and_empty():
    assert format_search_result({"error": "quota"}) == ToolOutput.error("Search error: quota")
    assert format_search_result({"results": []}).content == "No search results found."


def test_format_articles_and_trends_handle_empty_and_malformed_data():
    assert format_articles([]).content == "No articles found."
    assert format_articles({"unexpected": True}).content == "No articles found."
    assert format_trends(["not a dict"]).content == "No trending terms returned."


@pytest.mark.parametrize(
    ("raw", "volume"),
    [
        ("200K+", 200_000),
        ("2.5M+", 2_500_000),
        ("20,000+", 20_000),
        (500, 500),
        (None, None),
        ("", None),
        ("a lot", None),
    ],
)
def test_parse_volume(raw: object, volume: int | None):
    assert parse_volume(raw) == volume


async def test_web_search_calls_tavily_with_validated_query(monkeypatch: pytest.MonkeyPatch):
    seen = {}

    def fake_search(query, **kwargs):
        seen["query"] = query
        seen.update(kwargs)
        return {"results": [{"title": "T", "url": "https://u.test", "content": "c"}]}

    monkeypatch.setattr(web_search, "search_tavily", fake_search)
    out = await web_search.WEB_SEARCH.call({"query": " latest AI news "})

    assert seen["query"] == "latest AI news"
    assert seen["include_answer"] is True
    assert out.sources[0].url == "https://u.test"


async def test_execute_turns_every_failure_into_an_observation():
    async def ok(args: WebSearchInput) -> ToolOutput:
        return ToolOutput(f"searched {args.query}")

    async def broken(args: WebSearchInput) -> ToolOutput:
        raise RuntimeError("boom")

    good = AgentTool("search", "Search.", WebSearchInput, ok)
    bad = AgentTool("search", "Search.", WebSearchInput, broken)

    assert await execute(good, "search", {"query": "x"}) == ToolOutput("searched x")
    assert await execute(None, "nope", {}) == ToolOutput.error("Unknown tool: nope")
    invalid = await execute(good, "search", {"query": ""})
    assert invalid.is_error and invalid.content.startswith("Invalid input: query")
    assert await execute(good, "search", "not json") == ToolOutput.error(
        "Invalid input: expected a JSON object of arguments"
    )
    assert await execute(bad, "search", {"query": "x"}) == ToolOutput.error("search failed: RuntimeError")


async def test_tools_are_enabled_only_when_configured(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tavily_api_key", "")
    monkeypatch.setattr(registry, "get_mcp_connection", lambda: None)
    assert await registry.get_enabled_tools() == []

    monkeypatch.setattr(settings, "tavily_api_key", "key")
    monkeypatch.setattr(registry, "get_mcp_connection", lambda: connection_to(fake_news_server([])))
    names = [t.name for t in await registry.get_enabled_tools()]
    assert names == ["tavily_web_search", "get_trending_terms", "get_news_by_keyword", "get_top_news"]


def test_format_articles_prefers_the_feed_publisher():
    out = format_articles(
        [
            {"title": "Farm bill passes", "url": "https://www.npr.org/a", "meta_site_name": "NPR",
             "publish_date": "2026-12-18T15:53:15+00:00"},
            {"title": "Undecoded link", "url": "https://news.google.com/rss/articles/x"},
        ]
    )  # fmt: skip
    assert "[1] Farm bill passes (NPR, 2026-12-18)" in out.content
    assert [s.publisher for s in out.sources] == ["NPR", "news.google.com"]
