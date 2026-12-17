"""
Runs cases through an agent, scores each turn and aggregates a report.

The agent is any callable that streams the agent event protocol
(app.services.agent.events), so the same runner drives the real providers and,
in tests, a scripted fake.
"""

from __future__ import annotations

import asyncio
import statistics
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from evals.cases import Case
from evals.scorers import DEFAULT_SCORERS, Score, Scorer, score
from evals.transcript import Transcript, record

AgentFn = Callable[[str, list[dict[str, str]]], AsyncIterator[dict[str, Any]]]
Judge = Callable[[Case, Transcript], Awaitable[Score | None]]


@dataclass(frozen=True)
class CaseResult:
    case: Case
    transcript: Transcript
    scores: tuple[Score, ...]

    @property
    def passed(self) -> bool:
        return all(s.passed is not False for s in self.scores)

    @property
    def failures(self) -> list[Score]:
        return [s for s in self.scores if s.passed is False]

    def to_dict(self) -> dict[str, Any]:
        t = self.transcript
        return {
            "id": self.case.id,
            "category": self.case.category,
            "prompt": self.case.prompt,
            "passed": self.passed,
            "scores": [asdict(s) for s in self.scores],
            "answer": t.answer,
            "tool_calls": [{"tool": c.tool, "input": c.input, "is_error": c.is_error} for c in t.tool_calls],
            "metrics": t.metrics,
            "error": t.error,
        }


def _rate(values: Sequence[bool]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def _percentile(values: Sequence[int], q: float) -> int | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return round(statistics.quantiles(values, n=100, method="inclusive")[round(q * 100) - 1])


@dataclass(frozen=True)
class Report:
    results: tuple[CaseResult, ...]

    @property
    def pass_rate(self) -> float:
        return _rate([r.passed for r in self.results]) or 0.0

    def by_scorer(self) -> dict[str, dict[str, Any]]:
        """Pass rate per scorer, over the cases where it applied."""
        outcomes: dict[str, list[bool]] = defaultdict(list)
        skipped: dict[str, int] = defaultdict(int)
        for r in self.results:
            for s in r.scores:
                if s.passed is None:
                    skipped[s.name] += 1
                else:
                    outcomes[s.name].append(s.passed)
        names = list(dict.fromkeys([*outcomes, *skipped]))
        return {n: {"pass_rate": _rate(outcomes[n]), "scored": len(outcomes[n]), "skipped": skipped[n]} for n in names}

    def by_category(self) -> dict[str, dict[str, Any]]:
        groups: dict[str, list[bool]] = defaultdict(list)
        for r in self.results:
            groups[r.case.category].append(r.passed)
        return {c: {"pass_rate": _rate(v), "cases": len(v)} for c, v in groups.items()}

    def performance(self) -> dict[str, Any]:
        metrics = [r.transcript.metrics for r in self.results]
        latency = sorted(m["latency_ms"] for m in metrics if m.get("latency_ms") is not None)
        first_token = sorted(m["time_to_first_token_ms"] for m in metrics if m.get("time_to_first_token_ms"))
        return {
            "latency_ms_p50": _percentile(latency, 0.5),
            "latency_ms_p95": _percentile(latency, 0.95),
            "time_to_first_token_ms_p50": _percentile(first_token, 0.5),
            "input_tokens": sum(m.get("input_tokens", 0) for m in metrics),
            "output_tokens": sum(m.get("output_tokens", 0) for m in metrics),
            "tool_calls": sum(m.get("tool_calls", 0) for m in metrics),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": {
                "cases": len(self.results),
                "passed": sum(r.passed for r in self.results),
                "pass_rate": self.pass_rate,
                "by_scorer": self.by_scorer(),
                "by_category": self.by_category(),
                "performance": self.performance(),
            },
            "results": [r.to_dict() for r in self.results],
        }


async def run_case(
    case: Case,
    agent: AgentFn,
    *,
    provider: str,
    available_tools: frozenset[str],
    scorers: tuple[Scorer, ...] = DEFAULT_SCORERS,
    judge: Judge | None = None,
) -> CaseResult:
    history = [m.model_dump() for m in case.history]
    transcript = await record(agent(case.prompt, history), provider=provider, available_tools=available_tools)
    scores = score(case, transcript, scorers)
    if judge is not None and not transcript.error:
        verdict = await judge(case, transcript)
        if verdict is not None:
            scores.append(verdict)
    return CaseResult(case, transcript, tuple(scores))


async def run_eval(
    cases: Sequence[Case],
    agent: AgentFn,
    *,
    provider: str,
    available_tools: frozenset[str],
    scorers: tuple[Scorer, ...] = DEFAULT_SCORERS,
    judge: Judge | None = None,
    concurrency: int = 4,
    on_result: Callable[[CaseResult], None] | None = None,
) -> Report:
    """Run every case (at most `concurrency` at a time) and return results in dataset order."""
    limit = asyncio.Semaphore(max(1, concurrency))

    async def one(case: Case) -> CaseResult:
        async with limit:
            result = await run_case(
                case, agent, provider=provider, available_tools=available_tools, scorers=scorers, judge=judge
            )
        if on_result is not None:
            on_result(result)
        return result

    results = await asyncio.gather(*(one(c) for c in cases))
    return Report(tuple(results))
