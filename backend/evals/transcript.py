"""A recorded agent turn: the answer, the tool calls and the turn's metrics."""

from __future__ import annotations

from collections.abc import AsyncIterable
from dataclasses import dataclass, field
from typing import Any

from app.services.turn_metrics import TurnMetrics


@dataclass(frozen=True)
class ToolCall:
    tool: str
    input: dict[str, Any]
    is_error: bool
    sources: tuple[dict[str, str], ...]
    output: str
    duration_ms: int

    @classmethod
    def from_event(cls, event: dict[str, Any]) -> ToolCall:
        return cls(
            tool=event["tool"],
            input=event.get("input") or {},
            is_error=bool(event.get("is_error")),
            sources=tuple(event.get("sources") or ()),
            output=event.get("output") or "",
            duration_ms=int(event.get("duration_ms") or 0),
        )


@dataclass(frozen=True)
class Transcript:
    answer: str
    tool_calls: tuple[ToolCall, ...] = ()
    # Tools the agent was offered; scorers skip checks that need a tool it didn't have.
    available_tools: frozenset[str] = frozenset()
    metrics: dict[str, Any] = field(default_factory=dict)
    # Set when the agent stream raised instead of finishing.
    error: str | None = None

    @property
    def tools_called(self) -> list[str]:
        return [c.tool for c in self.tool_calls]

    @property
    def source_urls(self) -> set[str]:
        return {s["url"] for c in self.tool_calls for s in c.sources if s.get("url")}


async def record(
    events: AsyncIterable[dict[str, Any]],
    *,
    provider: str,
    available_tools: frozenset[str] = frozenset(),
) -> Transcript:
    """Consume one agent turn's event stream into a Transcript. Never raises for agent errors."""
    metrics = TurnMetrics(provider=provider)
    parts: list[str] = []
    calls: list[ToolCall] = []
    error: str | None = None
    try:
        async for event in events:
            metrics.observe(event)
            if event["type"] == "token":
                parts.append(event["content"])
            elif event["type"] == "tool_end":
                calls.append(ToolCall.from_event(event))
    except Exception as e:  # a failing case is a result, not a crash of the whole run
        error = f"{type(e).__name__}: {e}"
    return Transcript(
        answer="".join(parts).strip(),
        tool_calls=tuple(calls),
        available_tools=available_tools,
        metrics=metrics.summary(),
        error=error,
    )
