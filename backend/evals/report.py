"""Human-readable rendering of an eval report (Markdown, for the terminal and CI summaries)."""

from __future__ import annotations

from typing import Any

from evals.runner import CaseResult, Report


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.0f}%"


def _ms(value: int | None) -> str:
    return "n/a" if value is None else f"{value / 1000:.1f} s"


def progress_line(result: CaseResult) -> str:
    mark = "PASS" if result.passed else "FAIL"
    why = "; ".join(f"{s.name}: {s.detail}" for s in result.failures)
    return f"{mark}  {result.case.id}" + (f"  ({why})" if why else "")


def to_markdown(report: Report, header: dict[str, Any] | None = None) -> str:
    summary = report.to_dict()["summary"]
    perf = summary["performance"]
    lines = ["# Agent eval report", ""]
    if header:
        lines += [" · ".join(f"**{k}:** {v}" for k, v in header.items()), ""]
    lines += [
        f"**{summary['passed']}/{summary['cases']} cases passed ({_pct(summary['pass_rate'])})**",
        "",
        "| Scorer | Pass rate | Scored | Skipped |",
        "|---|---|---|---|",
        *(
            f"| {name} | {_pct(s['pass_rate'])} | {s['scored']} | {s['skipped']} |"
            for name, s in summary["by_scorer"].items()
        ),
        "",
        "| Category | Pass rate | Cases |",
        "|---|---|---|",
        *(f"| {name} | {_pct(c['pass_rate'])} | {c['cases']} |" for name, c in summary["by_category"].items()),
        "",
        f"Latency p50 {_ms(perf['latency_ms_p50'])}, p95 {_ms(perf['latency_ms_p95'])}; "
        f"first token p50 {_ms(perf['time_to_first_token_ms_p50'])}; "
        f"{perf['tool_calls']} tool calls; {perf['input_tokens']:,} input / {perf['output_tokens']:,} output tokens.",
    ]
    failed = [r for r in report.results if not r.passed]
    if failed:
        lines += ["", "## Failures", ""]
        for r in failed:
            lines.append(f"- **{r.case.id}**: " + "; ".join(f"{s.name}: {s.detail}" for s in r.failures))
    return "\n".join(lines) + "\n"
