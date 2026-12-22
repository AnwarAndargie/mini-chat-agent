"""
Google News & Trends tools, served by the MCP server.

The agent does not see the server's raw schemas. Each MCP tool gets a curated
adapter: a Pydantic input model (bounded result counts, normalized country
codes), a description written for tool selection, and a formatter that turns
the result into numbered, citable text plus Source records. Only adapters whose
tool the server actually advertises are offered to the model.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_validator

from app.services.agent.tools.base import AgentTool, Source, ToolOutput, Trend, dedupe_sources, publisher_of
from app.services.tools.mcp_client import McpConnection, McpToolError

logger = logging.getLogger(__name__)

NEWS_BY_KEYWORD = "get_news_by_keyword"
NEWS_BY_LOCATION = "get_news_by_location"
NEWS_BY_TOPIC = "get_news_by_topic"
TOP_NEWS = "get_top_news"
TRENDING_TERMS = "get_trending_terms"

_MAX_SOURCES = 8
_TRENDS_SHOWN = 15
_NEWS_PER_TREND = 2

# Common names the model (or a user) may use that are not ISO 3166-1 alpha-2 codes.
_COUNTRY_ALIASES = {
    "UK": "GB",
    "ENGLAND": "GB",
    "BRITAIN": "GB",
    "GREAT BRITAIN": "GB",
    "UNITED KINGDOM": "GB",
    "USA": "US",
    "UNITED STATES": "US",
    "AMERICA": "US",
}

# Topics Google News accepts (from the MCP server's documentation).
Topic = Literal[
    "WORLD", "NATION", "BUSINESS", "TECHNOLOGY", "ENTERTAINMENT", "SPORTS", "SCIENCE", "HEALTH",
    "POLITICS", "CELEBRITIES", "TV", "MUSIC", "MOVIES", "THEATER", "SOCCER", "CYCLING", "MOTOR SPORTS",
    "TENNIS", "COMBAT SPORTS", "BASKETBALL", "BASEBALL", "FOOTBALL", "SPORTS BETTING", "WATER SPORTS",
    "HOCKEY", "GOLF", "CRICKET", "RUGBY", "ECONOMY", "PERSONAL FINANCE", "FINANCE", "DIGITAL CURRENCIES",
    "MOBILE", "ENERGY", "GAMING", "INTERNET SECURITY", "GADGETS", "VIRTUAL REALITY", "ROBOTICS", "NUTRITION",
    "PUBLIC HEALTH", "MENTAL HEALTH", "MEDICINE", "SPACE", "WILDLIFE", "ENVIRONMENT", "NEUROSCIENCE", "PHYSICS",
    "GEOLOGY", "PALEONTOLOGY", "SOCIAL SCIENCES", "EDUCATION", "JOBS", "ONLINE EDUCATION", "HIGHER EDUCATION",
    "VEHICLES", "ARTS-DESIGN", "BEAUTY", "FOOD", "TRAVEL", "SHOPPING", "HOME", "OUTDOORS", "FASHION",
]  # fmt: skip


def _upper(value: Any) -> Any:
    return value.strip().upper() if isinstance(value, str) else value


# -----------------------------------------------------------------------------
# Inputs (what the model may send)
# -----------------------------------------------------------------------------


class _NewsWindow(BaseModel):
    period_days: int = Field(7, ge=1, le=30, description="How many days back to look (1-30).")
    max_results: int = Field(5, ge=1, le=10, description="Number of articles to return (1-10).")


class NewsByKeywordInput(_NewsWindow):
    keyword: str = Field(..., min_length=1, max_length=200, description="Search term, e.g. 'Nvidia earnings'.")


class NewsByLocationInput(_NewsWindow):
    location: str = Field(..., min_length=1, max_length=100, description="City, region or country, e.g. 'Nairobi'.")


class NewsByTopicInput(_NewsWindow):
    topic: Annotated[Topic, BeforeValidator(_upper)] = Field(..., description="A Google News topic, e.g. TECHNOLOGY.")


class TopNewsInput(_NewsWindow):
    period_days: int = Field(1, ge=1, le=7, description="How many days back to look (1-7).")


class TrendingTermsInput(BaseModel):
    geo: str = Field(
        "US",
        description="ISO 3166-1 alpha-2 country code, e.g. US, GB, IN, DE, JP. Use GB for the United Kingdom.",
    )

    @field_validator("geo")
    @classmethod
    def _normalize_geo(cls, v: str) -> str:
        code = (v or "US").strip().upper()
        code = _COUNTRY_ALIASES.get(code, code)
        if len(code) != 2 or not code.isalpha():
            raise ValueError(f"'{v}' is not a two-letter country code")
        return code


# -----------------------------------------------------------------------------
# Server arguments (what the MCP server receives)
# -----------------------------------------------------------------------------

# Headlines and links only: no per-article LLM summaries (MCP sampling) and no
# full text, which keeps a call to a few seconds and the observation short.
_LIGHT_FETCH = {"full_data": False, "summarize": False}


def _window(args: _NewsWindow) -> dict[str, Any]:
    return {"period": args.period_days, "max_results": args.max_results, **_LIGHT_FETCH}


# -----------------------------------------------------------------------------
# Result formatting (what the model reads)
# -----------------------------------------------------------------------------


def format_articles(data: Any) -> ToolOutput:
    articles = [a for a in (data if isinstance(data, list) else []) if isinstance(a, dict) and a.get("url")]
    if not articles:
        return ToolOutput("No articles found.")
    lines: list[str] = []
    sources: list[Source] = []
    for i, article in enumerate(articles, start=1):
        url = str(article["url"])
        title = str(article.get("title") or url)
        publisher = str(article.get("meta_site_name") or "") or publisher_of(url)
        published = article.get("publish_date")
        meta = ", ".join(p for p in (publisher, str(published)[:10] if published else None) if p)
        lines.append(f"[{i}] {title}" + (f" ({meta})" if meta else "") + f"\n    {url}")
        summary = article.get("summary")
        if summary:
            lines.append(f"    {str(summary)[:300]}")
        sources.append(
            Source(title=title, url=url, publisher=publisher, published=str(published) if published else None)
        )
    return ToolOutput("\n".join(lines), dedupe_sources(sources, _MAX_SOURCES))


_VOLUME = re.compile(r"(\d+(?:\.\d+)?)([KM]?)\+?")
_VOLUME_UNITS = {"": 1, "K": 1_000, "M": 1_000_000}


def parse_volume(volume: Any) -> int | None:
    """Google's search volume as a number: '200K+' and '200,000+' both give 200000."""
    match = _VOLUME.fullmatch(str(volume or "").strip().upper().replace(",", ""))
    return round(float(match[1]) * _VOLUME_UNITS[match[2]]) if match else None


def format_trends(data: Any) -> ToolOutput:
    trends = [t for t in (data if isinstance(data, list) else []) if isinstance(t, dict) and t.get("keyword")]
    if not trends:
        return ToolOutput("No trending terms returned.")
    lines: list[str] = []
    sources: list[Source] = []
    ranked: list[Trend] = []
    for i, trend in enumerate(trends[:_TRENDS_SHOWN], start=1):
        volume = trend.get("volume")
        lines.append(f"{i}. {trend['keyword']}" + (f" ({volume} searches)" if volume else ""))
        ranked.append(Trend(term=str(trend["keyword"]), volume=parse_volume(volume)))
        related = trend.get("trend_keywords") or []
        if related:
            lines.append(f"   related: {', '.join(str(k) for k in related[:5])}")
        for item in (trend.get("news") or [])[:_NEWS_PER_TREND]:
            if not isinstance(item, dict) or not item.get("url"):
                continue
            url = str(item["url"])
            title = str(item.get("title") or url)
            publisher = item.get("source") or publisher_of(url)
            lines.append(f"   news: {title} ({publisher}) {url}")
            sources.append(Source(title=title, url=url, publisher=publisher))
    return ToolOutput("\n".join(lines), dedupe_sources(sources, _MAX_SOURCES), tuple(ranked))


# -----------------------------------------------------------------------------
# Adapters
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class McpToolAdapter:
    mcp_name: str
    description: str
    args_model: type[BaseModel]
    to_arguments: Callable[[Any], dict[str, Any]]
    format: Callable[[Any], ToolOutput]

    def bind(self, connection: McpConnection) -> AgentTool:
        async def run(args: BaseModel) -> ToolOutput:
            try:
                data = await connection.call_tool(self.mcp_name, self.to_arguments(args))
            except McpToolError as e:
                logger.warning("%s", str(e)[:200])
                return ToolOutput.error(
                    "The news and trends service is temporarily unavailable. "
                    "Say so briefly, and use web search instead if it can answer the question."
                )
            return self.format(data)

        return AgentTool(name=self.mcp_name, description=self.description, args_model=self.args_model, run=run)


ADAPTERS: tuple[McpToolAdapter, ...] = (
    McpToolAdapter(
        mcp_name=TRENDING_TERMS,
        description=(
            "Today's trending Google searches for one country, ranked by search volume, each with "
            "related terms and the news stories behind it. Use when the user asks what is trending, "
            "popular or blowing up right now."
        ),
        args_model=TrendingTermsInput,
        to_arguments=lambda a: {"geo": a.geo, "full_data": True},
        format=format_trends,
    ),
    McpToolAdapter(
        mcp_name=NEWS_BY_KEYWORD,
        description=(
            "Recent Google News articles matching a keyword or phrase. Use to find coverage of a "
            "specific company, person, product or event, e.g. to explain why something is trending."
        ),
        args_model=NewsByKeywordInput,
        to_arguments=lambda a: {"keyword": a.keyword, **_window(a)},
        format=format_articles,
    ),
    McpToolAdapter(
        mcp_name=NEWS_BY_LOCATION,
        description="Recent Google News articles about a place (city, region or country).",
        args_model=NewsByLocationInput,
        to_arguments=lambda a: {"location": a.location, **_window(a)},
        format=format_articles,
    ),
    McpToolAdapter(
        mcp_name=NEWS_BY_TOPIC,
        description="Recent Google News articles in one topic section, e.g. TECHNOLOGY, BUSINESS, SPORTS, HEALTH.",
        args_model=NewsByTopicInput,
        to_arguments=lambda a: {"topic": a.topic, **_window(a)},
        format=format_articles,
    ),
    McpToolAdapter(
        mcp_name=TOP_NEWS,
        description="Today's top Google News headlines. Use for 'what's in the news' with no specific subject.",
        args_model=TopNewsInput,
        to_arguments=lambda a: _window(a),
        format=format_articles,
    ),
)


async def discover_news_tools(connection: McpConnection) -> list[AgentTool]:
    """Agent tools for the adapters whose MCP tool the server currently advertises."""
    advertised = await connection.list_tools()
    tools = [adapter.bind(connection) for adapter in ADAPTERS if adapter.mcp_name in advertised]
    unadapted = sorted(set(advertised) - {a.mcp_name for a in ADAPTERS})
    if unadapted:
        logger.info("MCP tools without an adapter are not offered to the agent: %s", ", ".join(unadapted))
    return tools
