"""Provider dispatch and the Gemini (LangChain) wiring."""

from __future__ import annotations

import pytest

from app.core import settings
from app.services.agent import agent_service
from app.services.agent.tools import AgentTool, TrendsInput


async def scripted(*events):
    for e in events:
        yield e


@pytest.mark.parametrize("provider", ["gemini", "anthropic"])
async def test_dispatches_to_configured_provider(monkeypatch: pytest.MonkeyPatch, provider: str):
    monkeypatch.setattr(settings, "llm_provider", provider)
    monkeypatch.setattr(agent_service, "stream_gemini", lambda m, h: scripted({"type": "token", "content": "gemini"}))
    monkeypatch.setattr(agent_service, "stream_claude", lambda m, h: scripted({"type": "token", "content": "claude"}))

    events = [e async for e in agent_service.stream_agent_async("hi", [])]

    assert events == [{"type": "token", "content": "claude" if provider == "anthropic" else "gemini"}]


async def test_invoke_collects_tokens_and_skips_tool_events(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        agent_service,
        "stream_agent_async",
        lambda m, h: scripted(
            {"type": "tool_start", "tool": "google_trends"},
            {"type": "token", "content": "Top: "},
            {"type": "token", "content": "cup final "},
        ),
    )
    assert await agent_service.invoke_agent_async("trends?", []) == "Top: cup final"
    assert await agent_service.invoke_agent_async("   ", []) == "Please provide a message."


async def test_langchain_tool_validates_input_like_claude_does():
    seen = []

    async def run(args: TrendsInput) -> str:
        seen.append(args.geo)
        return "ok"

    lc_tool = agent_service._langchain_tool(AgentTool("google_trends", "Trends.", TrendsInput, run))

    assert await lc_tool.ainvoke({"geo": "UK"}) == "ok"
    assert seen == ["GB"]
    # Invalid input is returned to the model as an observation, not raised.
    out = await lc_tool.ainvoke({"geo": "Narnia"})
    assert "two-letter country code" in out
    assert seen == ["GB"]


@pytest.mark.parametrize(
    ("configured", "used"),
    [("gemini-2.5-pro", "gemini-2.5-pro"), ("gemini-3-pro", "gemini-2.5-flash"), ("", "gemini-2.5-flash")],
)
def test_gemini_model_guard(monkeypatch: pytest.MonkeyPatch, configured: str, used: str):
    monkeypatch.setattr(settings, "gemini_model", configured)
    assert agent_service._gemini_model() == used


def test_extract_text_handles_gemini_part_lists():
    assert agent_service._extract_text([{"type": "text", "text": "Hel"}, "lo", {"type": "x"}]) == "Hello"
    assert agent_service._extract_text("plain") == "plain"
    assert agent_service._extract_text(None) == ""
