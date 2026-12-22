"""Claude agent loop, driven through the real SDK against a fake Messages API."""

from __future__ import annotations

from typing import Any

import pytest
from anthropic.types.beta import BetaMessage

from app.core import settings
from app.services.agent import anthropic_agent
from app.services.agent.tools import AgentTool, Source, ToolOutput
from app.services.agent.tools.news import TrendingTermsInput
from app.services.agent.tools.web_search import WebSearchInput
from tests.fakes import FakeAnthropicAPI, message_stream

FALLBACK_BLOCK = {
    "type": "fallback",
    "from": {"model": "claude-opus-5-5"},
    "to": {"model": "claude-opus-4-8"},
    "trigger": {"type": "refusal", "category": None},
}


async def collect(gen) -> list[dict[str, Any]]:
    return [e async for e in gen]


def text_of(events: list[dict[str, Any]]) -> str:
    return "".join(e["content"] for e in events if e["type"] == "token")


@pytest.fixture
def trends_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the enabled tools with a recording trends tool (no network)."""
    calls: list[str] = []

    async def fake_trends(args: TrendingTermsInput) -> ToolOutput:
        calls.append(args.geo)
        return ToolOutput("1. Cup final (500K+ searches)", (Source("Final report", "https://bbc.test/1", "BBC"),))

    async def fake_search(args: WebSearchInput) -> ToolOutput:
        return ToolOutput("[1] result")

    tools = [
        AgentTool("tavily_web_search", "Search the web.", WebSearchInput, fake_search),
        AgentTool("get_trending_terms", "Trending searches.", TrendingTermsInput, fake_trends),
    ]

    async def enabled_tools() -> list[AgentTool]:
        return tools

    monkeypatch.setattr(anthropic_agent, "get_enabled_tools", enabled_tools)
    return calls


async def test_streams_plain_answer_and_sends_expected_request(claude_api: FakeAnthropicAPI, trends_calls):
    claude_api.stream(message_stream([{"type": "text", "text": "Paris is the capital."}]))

    events = await collect(anthropic_agent.stream_claude("Capital of France?", []))

    assert text_of(events) == "Paris is the capital."
    assert trends_calls == []
    body = claude_api.requests[0]
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"] == {"effort": "medium"}
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in claude_api.headers[0]["anthropic-beta"]
    assert body["messages"] == [{"role": "user", "content": "Capital of France?"}]
    assert {t["name"] for t in body["tools"]} == {"tavily_web_search", "get_trending_terms"}
    assert all(t["eager_input_streaming"] is True for t in body["tools"])
    # Sampling parameters are rejected by current models; never send them.
    assert not {"temperature", "top_p", "top_k"} & body.keys()


async def test_tool_loop_runs_tool_and_echoes_turn_unchanged(claude_api: FakeAnthropicAPI, trends_calls):
    claude_api.stream(
        message_stream(
            [
                {"type": "thinking", "thinking": "", "signature": "sig-abc"},
                {"type": "tool_use", "id": "toolu_1", "name": "get_trending_terms", "input": {"geo": "UK"}},
            ],
            stop_reason="tool_use",
        )
    )
    claude_api.stream(message_stream([{"type": "text", "text": "The cup final is trending."}]))

    events = await collect(anthropic_agent.stream_claude("What's trending in the UK?", []))

    assert {"type": "tool_start", "id": "toolu_1", "tool": "get_trending_terms"} in events
    [end] = [e for e in events if e["type"] == "tool_end"]
    assert end["input"] == {"geo": "UK"}
    assert end["is_error"] is False
    assert end["sources"] == [{"title": "Final report", "url": "https://bbc.test/1", "publisher": "BBC"}]
    assert end["duration_ms"] >= 0
    assert end["output"] == "1. Cup final (500K+ searches)"  # the text the model saw, for evals
    assert text_of(events) == "The cup final is trending."
    assert trends_calls == ["GB"]  # "UK" normalized to the ISO code
    # One usage event per model call, for the turn's metrics.
    assert [e for e in events if e["type"] == "usage"] == 2 * [
        {"type": "usage", "model": "claude-opus-5-5", "input_tokens": 12, "output_tokens": 20}
    ]

    second = claude_api.requests[1]["messages"]
    assert second[0] == {"role": "user", "content": "What's trending in the UK?"}
    # The assistant turn comes back unchanged, thinking block (with signature) first.
    assert second[1]["role"] == "assistant"
    assert [b["type"] for b in second[1]["content"]] == ["thinking", "tool_use"]
    assert second[1]["content"][0]["signature"] == "sig-abc"
    assert second[2] == {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "1. Cup final (500K+ searches)"}],
    }
    # System prompt and tools are identical across the turn's requests.
    first = claude_api.requests[0]
    assert first["system"] == claude_api.requests[1]["system"]
    assert first["tools"] == claude_api.requests[1]["tools"]


async def test_tool_calls_in_one_step_run_concurrently_and_report_in_order(claude_api, trends_calls):
    claude_api.stream(
        message_stream(
            [
                {"type": "tool_use", "id": "toolu_a", "name": "get_trending_terms", "input": {"geo": "US"}},
                {"type": "tool_use", "id": "toolu_b", "name": "get_trending_terms", "input": {"geo": "DE"}},
            ],
            stop_reason="tool_use",
        )
    )
    claude_api.stream(message_stream([{"type": "text", "text": "Compared."}]))

    events = await collect(anthropic_agent.stream_claude("US vs Germany trends", []))

    assert sorted(trends_calls) == ["DE", "US"]
    assert [e["id"] for e in events if e["type"] == "tool_end"] == ["toolu_a", "toolu_b"]
    results = claude_api.requests[1]["messages"][2]["content"]
    assert [r["tool_use_id"] for r in results] == ["toolu_a", "toolu_b"]


async def test_invalid_tool_input_returns_error_result(claude_api: FakeAnthropicAPI, trends_calls):
    claude_api.stream(
        message_stream(
            [{"type": "tool_use", "id": "toolu_1", "name": "get_trending_terms", "input": {"geo": "Narnia"}}],
            stop_reason="tool_use",
        )
    )
    claude_api.stream(message_stream([{"type": "text", "text": "Which country did you mean?"}]))

    events = await collect(anthropic_agent.stream_claude("trends in Narnia", []))

    assert trends_calls == []
    result = claude_api.requests[1]["messages"][2]["content"][0]
    assert result["is_error"] is True
    assert "two-letter country code" in result["content"]
    assert text_of(events) == "Which country did you mean?"


async def test_mid_turn_fallback_echoes_only_what_the_api_accepts(claude_api: FakeAnthropicAPI, trends_calls):
    claude_api.stream(
        message_stream(
            [
                {"type": "thinking", "thinking": "", "signature": "declined"},
                {"type": "text", "text": "Let me check."},
                FALLBACK_BLOCK,
                {"type": "thinking", "thinking": "", "signature": "fallback-model"},
                {"type": "tool_use", "id": "toolu_9", "name": "get_trending_terms", "input": {"geo": "DE"}},
            ],
            stop_reason="tool_use",
            model="claude-opus-4-8",
        )
    )
    claude_api.stream(message_stream([{"type": "text", "text": " Done."}], model="claude-opus-4-8"))

    events = await collect(anthropic_agent.stream_claude("trends in Germany", []))

    assert trends_calls == ["DE"]
    assert text_of(events) == "Let me check. Done."
    echoed = claude_api.requests[1]["messages"][1]["content"]
    assert [b["type"] for b in echoed] == ["text", "fallback", "thinking", "tool_use"]
    assert echoed[2]["signature"] == "fallback-model"


async def test_refusal_before_output_gives_message(claude_api: FakeAnthropicAPI, trends_calls):
    claude_api.stream(message_stream([], stop_reason="refusal"))

    events = await collect(anthropic_agent.stream_claude("something declined", []))

    assert "can't help with that" in text_of(events)
    assert len(claude_api.requests) == 1


async def test_tool_input_cut_off_is_never_run(claude_api: FakeAnthropicAPI, trends_calls):
    claude_api.stream(
        message_stream(
            [{"type": "tool_use", "id": "toolu_1", "name": "get_trending_terms", "input": {"geo": "US"}}],
            stop_reason="max_tokens",
        )
    )

    events = await collect(anthropic_agent.stream_claude("trends", []))

    assert trends_calls == []
    assert "cut off" in text_of(events)


async def test_rate_limit_becomes_friendly_message(claude_api: FakeAnthropicAPI, trends_calls):
    claude_api.error(429, "rate_limit_error")

    events = await collect(anthropic_agent.stream_claude("hi", []))

    assert text_of(events) == "Service is temporarily busy. Please try again in a moment."


async def test_stops_at_max_iterations(claude_api: FakeAnthropicAPI, trends_calls, monkeypatch):
    monkeypatch.setattr(settings, "agent_max_iterations", 2)
    for i in range(2):
        claude_api.stream(
            message_stream(
                [{"type": "tool_use", "id": f"toolu_{i}", "name": "get_trending_terms", "input": {"geo": "US"}}],
                stop_reason="tool_use",
            )
        )

    events = await collect(anthropic_agent.stream_claude("loop forever", []))

    assert len(claude_api.requests) == 2
    assert "maximum number of tool steps" in text_of(events)


async def test_no_fallback_for_models_without_server_side_fallback(claude_api, trends_calls, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_model", "claude-haiku-5-5")
    claude_api.stream(message_stream([{"type": "text", "text": "ok"}], model="claude-haiku-5-5"))

    await collect(anthropic_agent.stream_claude("hi", []))

    assert "fallbacks" not in claude_api.requests[0]
    assert "anthropic-beta" not in claude_api.headers[0]


def test_history_must_start_with_user_turn():
    history = [
        {"role": "assistant", "content": "orphaned reply"},
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": ""},
        {"role": "system", "content": "ignored"},
        {"role": "assistant", "content": "answer"},
    ]
    assert anthropic_agent.history_to_messages(history) == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "answer"},
    ]


def test_echo_content_drops_declined_attempt_before_fallback():
    message = BetaMessage.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-4-8",
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
            "content": [
                {"type": "thinking", "thinking": "", "signature": "s1"},
                {"type": "text", "text": "Partial "},
                FALLBACK_BLOCK,
                {"type": "thinking", "thinking": "", "signature": "s2"},
                {"type": "text", "text": "answer"},
            ],
        }
    )

    kept = anthropic_agent.echo_content(message.content)

    assert [b.type for b in kept] == ["text", "fallback", "thinking", "text"]
    assert kept[2].signature == "s2"


def test_echo_content_without_fallback_is_unchanged():
    message = BetaMessage.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
            "content": [{"type": "thinking", "thinking": "", "signature": "s1"}, {"type": "text", "text": "hi"}],
        }
    )
    assert anthropic_agent.echo_content(message.content) == list(message.content)
