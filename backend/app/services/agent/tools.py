"""
Provider-neutral tool registry.

Each tool is declared once: a name, a description, a Pydantic model for its
input, and an async function that returns the observation string the model sees.
The Gemini (LangChain) and Anthropic agents both build their tool definitions
from this list, so the two providers always expose the same tools.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.core import settings
from app.services.tools.google_trends_mcp import get_google_trends_async, is_mcp_available
from app.services.tools.tavily import is_tavily_available, search_tavily

logger = logging.getLogger(__name__)

WEB_SEARCH_TOOL = "tavily_web_search"
TRENDS_TOOL = "google_trends"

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


# -----------------------------------------------------------------------------
# Tool inputs
# -----------------------------------------------------------------------------


class WebSearchInput(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=400,
        description="A focused web search query, e.g. 'EU AI Act enforcement date'.",
    )

    @field_validator("query")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("query cannot be empty")
        return v


class TrendsInput(BaseModel):
    geo: str = Field(
        "US",
        description=(
            "ISO 3166-1 alpha-2 country code, e.g. US, GB, IN, DE, JP. "
            "Use GB for the United Kingdom."
        ),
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
# Result formatting (what the model reads)
# -----------------------------------------------------------------------------


def describe_validation_error(error: ValidationError) -> str:
    """Tool-input validation failure, phrased so the model can correct its next call."""
    problems = "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in error.errors()
    )
    return f"Invalid input: {problems}"


def format_search_result(payload: dict[str, Any]) -> str:
    if payload.get("error"):
        return f"Search error: {payload['error']}"
    results = payload.get("results") or []
    lines = [
        f"- {r.get('title', '')} ({r.get('url', '')}): {str(r.get('content', ''))[:300]}"
        for r in results[:5]
    ]
    answer = payload.get("answer")
    if answer:
        return f"Answer: {answer}\n\nSources:\n" + "\n".join(lines)
    return "\n".join(lines) if lines else "No search results found."


def format_trends_result(payload: dict[str, Any]) -> str:
    if payload.get("error"):
        return f"Trends error: {payload['error']}"
    trends = payload.get("trends") or []
    if not trends:
        return "No trending terms returned."
    lines = []
    for t in trends[:15]:
        if isinstance(t, dict):
            kw = t.get("keyword", t.get("name", ""))
            vol = t.get("volume", "")
            lines.append(f"- {kw}" + (f" (volume: {vol})" if vol else ""))
        else:
            lines.append(f"- {t}")
    return "\n".join(lines)


# -----------------------------------------------------------------------------
# Tool implementations
# -----------------------------------------------------------------------------


async def run_web_search(args: WebSearchInput) -> str:
    payload = await asyncio.to_thread(
        search_tavily,
        args.query,
        max_results=settings.tavily_max_results,
        include_answer=True,
    )
    return format_search_result(payload)


async def run_trends(args: TrendsInput) -> str:
    try:
        payload = await get_google_trends_async(geo=args.geo, full_data=False)
    except Exception as e:  # MCP server down or misbehaving
        logger.warning("Google Trends tool error: %s", str(e)[:200])
        return (
            "Trends error: The trends service is temporarily unavailable. "
            "Please try again later, or ask something else."
        )
    return format_trends_result(payload)


# -----------------------------------------------------------------------------
# Registry
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentTool:
    name: str
    description: str
    args_model: type[BaseModel]
    run: Callable[[Any], Awaitable[str]]

    async def call(self, raw_input: dict[str, Any]) -> str:
        """Validate raw model input against the schema, then run the tool."""
        args = self.args_model.model_validate(raw_input)
        return await self.run(args)


WEB_SEARCH = AgentTool(
    name=WEB_SEARCH_TOOL,
    description=(
        "Search the web for current information: recent events, facts, documentation, "
        "or anything that needs up-to-date sources. Returns titles, URLs and snippets."
    ),
    args_model=WebSearchInput,
    run=run_web_search,
)

TRENDS = AgentTool(
    name=TRENDS_TOOL,
    description=(
        "Get today's trending Google search terms for one country. Use only when the user "
        "asks what is trending or for Google Trends. Not for definitions or general web "
        f"search; use {WEB_SEARCH_TOOL} for those."
    ),
    args_model=TrendsInput,
    run=run_trends,
)


def get_enabled_tools() -> list[AgentTool]:
    """Tools whose backends are configured. A tool without a backend is not offered."""
    tools: list[AgentTool] = []
    if is_tavily_available():
        tools.append(WEB_SEARCH)
    if is_mcp_available():
        tools.append(TRENDS)
    return tools
