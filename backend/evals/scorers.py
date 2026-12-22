"""
Deterministic scorers: each checks one property of a recorded turn against its case.

A scorer returns a Score whose `passed` is True, False, or None when the check does
not apply (for example, a tool check when that tool was not offered to the agent).
Scorers never call a model, so they are free to run and give the same verdict every time.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from evals.cases import ArgumentCheck, Case
from evals.transcript import Transcript

# Markdown links [text](https://...). Bare URLs are not counted as citations.
_LINK = re.compile(r"\[[^\]]+\]\((https?://[^\s)]+)\)")


@dataclass(frozen=True)
class Score:
    name: str
    passed: bool | None
    detail: str = ""

    @classmethod
    def skip(cls, name: str, detail: str) -> Score:
        return cls(name, None, detail)


Scorer = Callable[[Case, Transcript], Score | None]


def cited_urls(answer: str) -> list[str]:
    return _LINK.findall(answer)


def _normalize_url(url: str) -> str:
    return url.rstrip("/.,;")


def completed(case: Case, t: Transcript) -> Score:
    """The turn finished with a non-empty answer."""
    if t.error:
        return Score("completed", False, t.error)
    if not t.answer:
        return Score("completed", False, "empty answer")
    return Score("completed", True)


def tool_choice(case: Case, t: Transcript) -> Score | None:
    """The agent used a tool when it should, and none when it shouldn't."""
    expect = case.expect
    if expect.no_tools:
        if t.tool_calls:
            return Score("tool_choice", False, f"expected no tools, called {', '.join(t.tools_called)}")
        return Score("tool_choice", True)
    if not expect.tools_any:
        return None
    offered = set(expect.tools_any) & t.available_tools
    if not offered:
        return Score.skip("tool_choice", f"none of {', '.join(expect.tools_any)} was offered")
    used = offered & set(t.tools_called)
    if used:
        return Score("tool_choice", True, ", ".join(sorted(used)))
    called = ", ".join(t.tools_called) or "nothing"
    return Score("tool_choice", False, f"expected one of {', '.join(sorted(offered))}, called {called}")


def _matches(check: ArgumentCheck, t: Transcript) -> bool:
    pattern = re.compile(check.pattern, re.IGNORECASE)
    return any(
        c.tool == check.tool and check.field in c.input and pattern.search(str(c.input[check.field]))
        for c in t.tool_calls
    )


def tool_arguments(case: Case, t: Transcript) -> Score | None:
    """
    Arguments are right for the tools the agent chose. A check applies only when its
    tool was called: picking another acceptable tool is tool_choice's business.
    """
    checks = case.expect.arguments
    if not checks:
        return None
    applicable = [c for c in checks if c.tool in t.tools_called]
    if not applicable:
        return Score.skip("tool_arguments", "no checked tool was called")
    failed = [c for c in applicable if not _matches(c, t)]
    if failed:
        seen = "; ".join(f"{c.tool}({c.input})" for c in t.tool_calls if c.tool in {f.tool for f in failed})
        wanted = ", ".join(f"{f.tool}.{f.field} ~ /{f.pattern}/" for f in failed)
        return Score("tool_arguments", False, f"wanted {wanted}; got {seen}")
    return Score("tool_arguments", True)


def citations(case: Case, t: Transcript) -> Score | None:
    """
    Every link in the answer points at a source a tool actually returned: the agent
    never invents a URL. With must_cite, the answer also cites at least one source.
    """
    urls = cited_urls(t.answer)
    if not urls:
        if case.expect.must_cite and t.tool_calls:
            return Score("citations", False, "no source cited")
        return None
    known = {_normalize_url(u) for u in t.source_urls}
    invented = [u for u in urls if _normalize_url(u) not in known]
    if invented:
        return Score("citations", False, f"not from any tool result: {', '.join(invented[:3])}")
    return Score("citations", True, f"{len(urls)} link(s)")


def answer_content(case: Case, t: Transcript) -> Score | None:
    patterns = case.expect.answer_matches
    if not patterns:
        return None
    missing = [p for p in patterns if not re.search(p, t.answer, re.IGNORECASE)]
    if missing:
        return Score("answer_content", False, f"missing /{'/, /'.join(missing)}/")
    return Score("answer_content", True)


def tool_errors(case: Case, t: Transcript) -> Score | None:
    if not t.tool_calls:
        return None
    errors = [c.tool for c in t.tool_calls if c.is_error]
    if errors:
        return Score("tool_errors", False, f"{len(errors)} failed: {', '.join(errors)}")
    return Score("tool_errors", True)


def tool_budget(case: Case, t: Transcript) -> Score | None:
    limit = case.expect.max_tool_calls
    if limit is None:
        return None
    count = len(t.tool_calls)
    return Score("tool_budget", count <= limit, f"{count}/{limit} calls")


DEFAULT_SCORERS: tuple[Scorer, ...] = (
    completed,
    tool_choice,
    tool_arguments,
    citations,
    answer_content,
    tool_errors,
    tool_budget,
)


def score(case: Case, t: Transcript, scorers: tuple[Scorer, ...] = DEFAULT_SCORERS) -> list[Score]:
    """Run every scorer; drop the ones that don't apply to this case."""
    return [s for s in (scorer(case, t) for scorer in scorers) if s is not None]
