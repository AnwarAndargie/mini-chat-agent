"""
Per-turn metrics, gathered from the agent's event stream.

    metrics = TurnMetrics(provider="anthropic")
    async for event in agent_events:
        metrics.observe(event)
    summary = metrics.summary()

The summary is returned to the client in the `done` event, stored in the assistant
message's metadata and written to the log as one structured line.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class TurnMetrics:
    provider: str
    clock: Any = time.perf_counter  # injectable for tests
    model: str | None = None
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    _started: float = field(init=False)
    _first_token_at: float | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        self._started = self.clock()

    def observe(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "token" and event.get("content") and self._first_token_at is None:
            self._first_token_at = self.clock()
        elif kind == "usage":
            self.model = event.get("model") or self.model
            self.model_calls += 1
            self.input_tokens += int(event.get("input_tokens") or 0)
            self.output_tokens += int(event.get("output_tokens") or 0)
        elif kind == "tool_end":
            self.tool_calls += 1
            self.tool_errors += bool(event.get("is_error"))

    def _elapsed_ms(self, until: float) -> int:
        return round((until - self._started) * 1000)

    def summary(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "latency_ms": self._elapsed_ms(self.clock()),
            "time_to_first_token_ms": (
                self._elapsed_ms(self._first_token_at) if self._first_token_at is not None else None
            ),
            "model_calls": self.model_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "tool_calls": self.tool_calls,
            "tool_errors": self.tool_errors,
        }
