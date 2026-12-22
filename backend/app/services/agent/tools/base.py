"""
Provider-neutral tool types.

A tool is declared once: a name, a description, a Pydantic model for its input,
and an async function that returns a ToolOutput. The Claude and Gemini agents
both build their tool definitions from these, so the providers always expose
the same tools and validate input the same way.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar
from urllib.parse import urlparse

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

ArgsT = TypeVar("ArgsT", bound=BaseModel)


@dataclass(frozen=True)
class Source:
    """A document the answer can cite."""

    title: str
    url: str
    publisher: str | None = None
    published: str | None = None

    def to_dict(self) -> dict[str, str]:
        data = {"title": self.title, "url": self.url}
        if self.publisher:
            data["publisher"] = self.publisher
        if self.published:
            data["published"] = self.published
        return data


@dataclass(frozen=True)
class Trend:
    """A trending search. `volume` is the least number of searches Google reports for it."""

    term: str
    volume: int | None = None

    def to_dict(self) -> dict[str, str | int | None]:
        return {"term": self.term, "volume": self.volume}


@dataclass(frozen=True)
class ToolOutput:
    """What a tool returns: text for the model, plus the sources and trend data behind it."""

    content: str
    sources: tuple[Source, ...] = field(default_factory=tuple)
    trends: tuple[Trend, ...] = field(default_factory=tuple)
    is_error: bool = False

    @classmethod
    def error(cls, message: str) -> ToolOutput:
        return cls(content=message, is_error=True)


class ToolInputError(ValueError):
    """Tool input failed validation. The message is phrased for the model to correct its call."""


def describe_validation_error(error: ValidationError) -> str:
    """Tool-input validation failure, phrased so the model can correct its next call."""
    problems = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in error.errors())
    return f"Invalid input: {problems}"


@dataclass(frozen=True)
class AgentTool(Generic[ArgsT]):
    name: str
    description: str
    args_model: type[ArgsT]
    run: Callable[[ArgsT], Awaitable[ToolOutput]]

    @property
    def input_schema(self) -> dict[str, Any]:
        return self.args_model.model_json_schema()

    def parse(self, raw_input: Any) -> ArgsT:
        """Validate raw model input. Raises ToolInputError with a model-readable message."""
        if not isinstance(raw_input, dict):
            raise ToolInputError("Invalid input: expected a JSON object of arguments")
        try:
            return self.args_model.model_validate(raw_input)
        except ValidationError as e:
            raise ToolInputError(describe_validation_error(e)) from e

    async def call(self, raw_input: Any) -> ToolOutput:
        """Validate raw model input against the schema, then run the tool."""
        return await self.run(self.parse(raw_input))


def publisher_of(url: str) -> str | None:
    """Readable site name from a URL, e.g. 'bbc.co.uk'."""
    host = urlparse(url).hostname or ""
    return host.removeprefix("www.") or None


def dedupe_sources(sources: list[Source], limit: int) -> tuple[Source, ...]:
    """First `limit` sources with a URL, without repeating a URL."""
    seen: set[str] = set()
    unique: list[Source] = []
    for source in sources:
        if source.url and source.url not in seen:
            seen.add(source.url)
            unique.append(source)
        if len(unique) == limit:
            break
    return tuple(unique)


async def execute(tool: AgentTool | None, name: str, raw_input: Any) -> ToolOutput:
    """
    Run a tool call from the model and always return an observation.

    Unknown tools, invalid input and tool failures become error outputs the model
    can react to, so one bad call never ends the turn.
    """
    if tool is None:
        return ToolOutput.error(f"Unknown tool: {name}")
    try:
        return await tool.call(raw_input)
    except ToolInputError as e:
        return ToolOutput.error(str(e))
    except Exception as e:  # noqa: BLE001 - a failing tool is reported to the model, not raised
        logger.warning("Tool %s failed: %s", name, str(e)[:200])
        return ToolOutput.error(f"{name} failed: {type(e).__name__}")
