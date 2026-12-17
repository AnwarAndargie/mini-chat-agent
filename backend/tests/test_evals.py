"""Evals framework: dataset validation, scorers, runner and judge. No model is called."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import anthropic
import pytest

from app.services.agent.tools import news, web_search
from evals.cases import Case, DatasetError, load_cases
from evals.judge import GroundingJudge
from evals.report import to_markdown
from evals.run import select
from evals.runner import run_eval
from evals.scorers import (
    answer_content,
    citations,
    completed,
    score,
    tool_arguments,
    tool_budget,
    tool_choice,
)
from evals.transcript import ToolCall, Transcript, record
from tests.fakes import FakeAnthropicAPI

KNOWN_TOOLS = {
    web_search.WEB_SEARCH_TOOL,
    news.TRENDING_TERMS,
    news.NEWS_BY_KEYWORD,
    news.NEWS_BY_LOCATION,
    news.NEWS_BY_TOPIC,
    news.TOP_NEWS,
}
SOURCE = {"title": "Cup final", "url": "https://bbc.test/1", "publisher": "BBC"}


def make_case(**expect: Any) -> Case:
    return Case.model_validate({"id": "c", "category": "test", "prompt": "q", "expect": expect})


def call(tool: str, sources: tuple[dict[str, str], ...] = (), is_error: bool = False, **args: Any) -> ToolCall:
    return ToolCall(tool=tool, input=args, is_error=is_error, sources=sources, output="text", duration_ms=5)


def transcript(answer: str = "An answer.", *calls: ToolCall, tools: set[str] = KNOWN_TOOLS) -> Transcript:
    return Transcript(answer=answer, tool_calls=calls, available_tools=frozenset(tools))


# --- dataset ---------------------------------------------------------------


def test_golden_dataset_is_valid_and_uses_real_tool_names():
    cases = load_cases()
    assert len(cases) >= 15
    named = {t for c in cases for t in c.expect.tools_any} | {a.tool for c in cases for a in c.expect.arguments}
    assert named <= KNOWN_TOOLS
    for c in cases:
        assert not (c.expect.no_tools and c.expect.tools_any), c.id


def test_dataset_errors_name_the_line(tmp_path: Path):
    path = tmp_path / "bad.jsonl"
    path.write_text('{"id": "ok", "category": "x", "prompt": "q"}\n\n{"id": "x", "prompt": "q", "oops": 1}\n')
    with pytest.raises(DatasetError, match=r"bad.jsonl:3"):
        load_cases(path)


def test_dataset_rejects_duplicate_ids(tmp_path: Path):
    path = tmp_path / "dup.jsonl"
    line = json.dumps({"id": "same", "category": "x", "prompt": "q"})
    path.write_text(f"{line}\n{line}\n")
    with pytest.raises(DatasetError, match="duplicate case ids: same"):
        load_cases(path)


def test_select_filters_and_rejects_unknown_ids():
    cases = load_cases()
    assert [c.id for c in select(cases, ["trends-uk"], [])] == ["trends-uk"]
    assert {c.category for c in select(cases, [], ["no-tools"])} == {"no-tools"}
    with pytest.raises(SystemExit):
        select(cases, ["nope"], [])


# --- scorers ---------------------------------------------------------------


def test_completed_fails_on_errors_and_empty_answers():
    assert completed(make_case(), transcript()).passed is True
    assert completed(make_case(), transcript("")).passed is False
    errored = Transcript(answer="", error="RuntimeError: boom")
    assert completed(make_case(), errored).detail == "RuntimeError: boom"


def test_tool_choice():
    case = make_case(tools_any=["get_trending_terms"])
    assert tool_choice(case, transcript("a", call("get_trending_terms"))).passed is True
    wrong = tool_choice(case, transcript("a", call("tavily_web_search")))
    assert wrong.passed is False and "called tavily_web_search" in wrong.detail
    # The expected tool was not offered (its backend isn't configured): the check doesn't apply.
    assert tool_choice(case, transcript("a", tools={"tavily_web_search"})).passed is None


def test_tool_choice_no_tools():
    case = make_case(no_tools=True)
    assert tool_choice(case, transcript("Paris")).passed is True
    assert tool_choice(case, transcript("Paris", call("tavily_web_search"))).passed is False


def test_tool_arguments_apply_only_to_the_tools_called():
    case = make_case(
        arguments=[
            {"tool": "get_trending_terms", "field": "geo", "pattern": "^(IN|India)$"},
            {"tool": "get_trending_terms", "field": "geo", "pattern": "^(BR|Brazil)$"},
        ]
    )
    both = transcript("a", call("get_trending_terms", geo="in"), call("get_trending_terms", geo="Brazil"))
    assert tool_arguments(case, both).passed is True
    one = tool_arguments(case, transcript("a", call("get_trending_terms", geo="IN")))
    assert one.passed is False and "BR|Brazil" in one.detail
    assert tool_arguments(case, transcript("a", call("tavily_web_search", query="x"))).passed is None
    assert tool_arguments(make_case(), transcript()) is None


def test_citations_catch_invented_urls():
    t = transcript("Per [BBC](https://bbc.test/1).", call("get_trending_terms", sources=(SOURCE,)))
    assert citations(make_case(), t).passed is True
    invented = transcript(
        "See [BBC](https://bbc.test/1) and [Made up](https://fake.test/x).",
        call("get_trending_terms", sources=(SOURCE,)),
    )
    result = citations(make_case(), invented)
    assert result.passed is False and "https://fake.test/x" in result.detail


def test_citations_must_cite():
    used_tool = transcript("No links here.", call("get_trending_terms", sources=(SOURCE,)))
    assert citations(make_case(must_cite=True), used_tool).passed is False
    assert citations(make_case(), used_tool) is None
    # No tool ran (e.g. none was offered), so there was nothing to cite.
    assert citations(make_case(must_cite=True), transcript("No links.")) is None


def test_answer_content_and_budget():
    assert answer_content(make_case(answer_matches=["paris"]), transcript("It is Paris.")).passed is True
    assert answer_content(make_case(answer_matches=["391"]), transcript("About 400")).passed is False
    calls = [call("get_trending_terms")] * 3
    assert tool_budget(make_case(max_tool_calls=2), transcript("a", *calls)).passed is False
    assert tool_budget(make_case(max_tool_calls=3), transcript("a", *calls)).passed is True


def test_score_drops_checks_that_do_not_apply():
    names = [s.name for s in score(make_case(no_tools=True), transcript("Paris"))]
    assert names == ["completed", "tool_choice"]


# --- runner ----------------------------------------------------------------


async def scripted_agent(prompt: str, history: list[dict[str, str]]) -> AsyncIterator[dict[str, Any]]:
    if prompt == "boom":
        raise RuntimeError("model unavailable")
    if "trending" in prompt:
        yield {"type": "usage", "model": "m", "input_tokens": 100, "output_tokens": 10}
        yield {"type": "tool_start", "id": "t1", "tool": "get_trending_terms"}
        yield {
            "type": "tool_end",
            "id": "t1",
            "tool": "get_trending_terms",
            "input": {"geo": "GB" if not history else "DE"},
            "is_error": False,
            "sources": [SOURCE],
            "duration_ms": 40,
            "output": "1. Cup final (500K+ searches)",
        }
    yield {"type": "usage", "model": "m", "input_tokens": 120, "output_tokens": 20}
    yield {"type": "token", "content": "The [cup final](https://bbc.test/1) is trending."}


def cases_from(*rows: dict[str, Any]) -> list[Case]:
    return [Case.model_validate({"category": "test", **row}) for row in rows]


async def test_record_keeps_tool_output_and_metrics():
    t = await record(scripted_agent("what's trending", []), provider="fake")
    assert t.answer == "The [cup final](https://bbc.test/1) is trending."
    assert t.tool_calls[0].output == "1. Cup final (500K+ searches)"
    assert t.metrics["tool_calls"] == 1 and t.metrics["input_tokens"] == 220


async def test_run_eval_scores_and_aggregates():
    cases = cases_from(
        {
            "id": "uk",
            "prompt": "what's trending in the UK",
            "expect": {
                "tools_any": ["get_trending_terms"],
                "arguments": [{"tool": "get_trending_terms", "field": "geo", "pattern": "^GB$"}],
                "must_cite": True,
            },
        },
        {
            "id": "follow-up",
            "prompt": "and trending in Germany?",
            "history": [{"role": "user", "content": "uk?"}, {"role": "assistant", "content": "..."}],
            "expect": {"arguments": [{"tool": "get_trending_terms", "field": "geo", "pattern": "^DE$"}]},
        },
        {"id": "plain", "prompt": "capital of France", "expect": {"no_tools": True, "answer_matches": ["Paris"]}},
        {"id": "crash", "prompt": "boom"},
    )
    seen: list[str] = []
    report = await run_eval(
        cases,
        scripted_agent,
        provider="fake",
        available_tools=frozenset(KNOWN_TOOLS),
        on_result=lambda r: seen.append(r.case.id),
    )

    assert [r.case.id for r in report.results] == ["uk", "follow-up", "plain", "crash"]
    assert sorted(seen) == sorted(["uk", "follow-up", "plain", "crash"])
    assert {r.case.id: r.passed for r in report.results} == {
        "uk": True,
        "follow-up": True,
        "plain": False,  # answered with a link but no Paris
        "crash": False,
    }
    summary = report.to_dict()["summary"]
    assert summary["passed"] == 2 and summary["pass_rate"] == 0.5
    assert summary["by_scorer"]["completed"] == {"pass_rate": 0.75, "scored": 4, "skipped": 0}
    assert summary["by_category"] == {"test": {"pass_rate": 0.5, "cases": 4}}
    assert summary["performance"]["tool_calls"] == 2
    markdown = to_markdown(report, {"provider": "fake"})
    assert "**2/4 cases passed (50%)**" in markdown
    assert "**crash**: completed: RuntimeError: model unavailable" in markdown
    json.dumps(report.to_dict())  # the JSON report is serializable


async def test_run_eval_adds_the_judge_verdict():
    async def judge(case: Case, t: Transcript):
        from evals.scorers import Score

        return Score("grounding", False, "claim not in sources") if t.tool_calls else None

    cases = cases_from({"id": "uk", "prompt": "trending in the UK"}, {"id": "plain", "prompt": "hi"})
    report = await run_eval(cases, scripted_agent, provider="fake", available_tools=frozenset(), judge=judge)
    scores = {r.case.id: [s.name for s in r.scores] for r in report.results}
    assert "grounding" in scores["uk"] and "grounding" not in scores["plain"]
    assert not report.results[0].passed


# --- judge -----------------------------------------------------------------


@pytest.fixture
def judge_api() -> tuple[GroundingJudge, FakeAnthropicAPI]:
    import httpx2

    api = FakeAnthropicAPI()
    client = anthropic.AsyncAnthropic(
        api_key="test-key",
        max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(api.handler)),
    )
    return GroundingJudge(client=client), api


def judged_transcript() -> Transcript:
    return Transcript(
        answer="The [cup final](https://bbc.test/1) is trending.",
        tool_calls=(ToolCall("get_trending_terms", {"geo": "GB"}, False, (SOURCE,), "1. Cup final (500K+)", 10),),
    )


async def test_judge_sends_tool_outputs_and_parses_the_verdict(judge_api):
    judge, api = judge_api
    verdict = {"grounded": False, "answers_question": True, "unsupported_claims": ["won 3-1"], "rationale": "Score."}
    api.message([{"type": "text", "text": json.dumps(verdict)}])

    result = await judge(make_case(), judged_transcript())

    assert result.name == "grounding" and result.passed is False
    assert result.detail == "Score. Unsupported: won 3-1"
    body = api.requests[0]
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    prompt = body["messages"][0]["content"]
    assert "1. Cup final (500K+)" in prompt and '<tool_output tool="get_trending_terms"' in prompt


async def test_judge_skips_on_refusal_and_api_errors(judge_api):
    judge, api = judge_api
    api.message([], stop_reason="refusal")
    api.error(529, "overloaded_error")

    assert (await judge(make_case(), judged_transcript())).passed is None
    errored = await judge(make_case(), judged_transcript())
    assert errored.passed is None and "judge error" in errored.detail


async def test_judge_ignores_turns_without_tools(judge_api):
    judge, api = judge_api
    assert await judge(make_case(), Transcript(answer="Paris")) is None
    assert api.requests == []


async def test_cli_writes_reports_and_applies_fail_under(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys):
    from app.core import settings
    from evals import run

    async def no_tools() -> list[Any]:
        return []

    monkeypatch.setattr(run, "stream_agent_async", scripted_agent)
    monkeypatch.setattr(run, "get_enabled_tools", no_tools)
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    out, md = tmp_path / "report.json", tmp_path / "report.md"

    code = await run.main(["--category", "no-tools", "--out", str(out), "--markdown", str(md), "--fail-under", "1"])

    report = json.loads(out.read_text())
    assert report["summary"]["cases"] == 3
    assert code == 1  # the scripted agent never says "Paris", so not every case passes
    assert md.read_text().startswith("# Agent eval report")
    assert "FAIL  general-capital" in capsys.readouterr().out
