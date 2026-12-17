"""
Command line: run the golden dataset against the configured agent.

    python -m evals.run [--dataset PATH] [--case ID ...] [--category NAME ...]
                        [--provider anthropic|gemini] [--judge] [--judge-model MODEL]
                        [--concurrency N] [--out report.json] [--fail-under 0.8]

Reads the same settings as the API (backend/.env): the LLM provider and its key, the
Tavily key and the MCP server URL. Each case is one real agent turn, so a full run
costs model and Tavily calls; narrow it with --case or --category while iterating.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from app.core import settings
from app.core.logging import configure_logging
from app.services.agent import stream_agent_async
from app.services.agent.tools import get_enabled_tools
from evals.cases import DEFAULT_DATASET, Case, load_cases
from evals.report import progress_line, to_markdown
from evals.runner import Judge, run_eval


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.run", description=__doc__.split("\n\n")[0])
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--case", action="append", default=[], help="run only this case id (repeatable)")
    parser.add_argument("--category", action="append", default=[], help="run only this category (repeatable)")
    parser.add_argument("--provider", choices=["anthropic", "gemini"], help="override LLM_PROVIDER")
    parser.add_argument("--judge", action="store_true", help="also grade grounding with an LLM judge (Claude)")
    parser.add_argument("--judge-model", default=os.environ.get("EVAL_JUDGE_MODEL"))
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--out", type=Path, help="write the full JSON report here")
    parser.add_argument("--markdown", type=Path, help="write the Markdown summary here")
    parser.add_argument("--fail-under", type=float, default=0.0, help="exit 1 if the pass rate is below this (0-1)")
    return parser.parse_args(argv)


def select(cases: list[Case], ids: list[str], categories: list[str]) -> list[Case]:
    unknown = set(ids) - {c.id for c in cases}
    if unknown:
        raise SystemExit(f"unknown case id(s): {', '.join(sorted(unknown))}")
    return [c for c in cases if (not ids or c.id in ids) and (not categories or c.category in categories)]


def build_judge(model: str | None) -> Judge:
    from evals.judge import DEFAULT_JUDGE_MODEL, GroundingJudge

    return GroundingJudge(model=model or DEFAULT_JUDGE_MODEL)


async def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging("WARNING", "text")
    if args.provider:
        settings.llm_provider = args.provider
    if not settings.llm_configured:
        print(f"No credentials for LLM_PROVIDER={settings.llm_provider}; see backend/.env.example.", file=sys.stderr)
        return 2

    cases = select(load_cases(args.dataset), args.case, args.category)
    tools = frozenset(t.name for t in await get_enabled_tools())
    print(f"{len(cases)} case(s) on {settings.llm_provider}; tools: {', '.join(sorted(tools)) or 'none'}\n")

    report = await run_eval(
        cases,
        stream_agent_async,
        provider=settings.llm_provider,
        available_tools=tools,
        judge=build_judge(args.judge_model) if args.judge else None,
        concurrency=args.concurrency,
        on_result=lambda r: print(progress_line(r), flush=True),
    )

    model = settings.anthropic_model if settings.llm_provider == "anthropic" else settings.gemini_model
    markdown = to_markdown(report, {"provider": settings.llm_provider, "model": model, "judge": args.judge})
    print("\n" + markdown)
    if args.out:
        args.out.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(markdown, encoding="utf-8")
    return 1 if report.pass_rate < args.fail_under else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
