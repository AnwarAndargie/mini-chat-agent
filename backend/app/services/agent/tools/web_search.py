"""Web search tool (Tavily)."""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.core import settings
from app.services.agent.tools.base import AgentTool, Source, ToolOutput, dedupe_sources, publisher_of
from app.services.tools.tavily import search_tavily

WEB_SEARCH_TOOL = "tavily_web_search"
_SNIPPET_CHARS = 300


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


def _source(result: dict[str, Any]) -> Source:
    url = result.get("url") or ""
    return Source(title=result.get("title") or url, url=url, publisher=publisher_of(url))


def format_search_result(payload: dict[str, Any]) -> ToolOutput:
    if payload.get("error"):
        return ToolOutput.error(f"Search error: {payload['error']}")
    results = (payload.get("results") or [])[:5]
    sources = dedupe_sources([_source(r) for r in results], limit=5)
    lines = [
        f"[{i}] {r.get('title', '')} ({r.get('url', '')}): {str(r.get('content', ''))[:_SNIPPET_CHARS]}"
        for i, r in enumerate(results, start=1)
    ]
    if not lines:
        return ToolOutput("No search results found.")
    body = "\n".join(lines)
    answer = payload.get("answer")
    content = f"Answer: {answer}\n\nSources:\n{body}" if answer else body
    return ToolOutput(content, sources)


async def run_web_search(args: WebSearchInput) -> ToolOutput:
    payload = await asyncio.to_thread(
        search_tavily,
        args.query,
        max_results=settings.tavily_max_results,
        include_answer=True,
    )
    return format_search_result(payload)


WEB_SEARCH = AgentTool(
    name=WEB_SEARCH_TOOL,
    description=(
        "Search the web for current information: recent events, facts, documentation, or anything "
        "that needs up-to-date sources. Returns numbered results with titles, URLs and snippets."
    ),
    args_model=WebSearchInput,
    run=run_web_search,
)
