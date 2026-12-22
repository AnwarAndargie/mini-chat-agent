"""Provider dispatch, and the Gemini LangGraph agent driven by a scripted chat model."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from langchain_core.outputs import ChatGenerationChunk

from app.core import settings
from app.services.agent import agent_service, gemini_agent
from app.services.agent.tools import AgentTool, Source, ToolOutput
from app.services.agent.tools.news import TrendingTermsInput


async def scripted(*events):
    for e in events:
        yield e


class ScriptedChatModel(GenericFakeChatModel):
    """
    Replays AIMessages in order, streaming them like a provider does: text word by
    word, tool calls as tool-call chunks. Records bound tools and model inputs.
    """

    bound_tools: list[dict[str, Any]] = []
    seen_inputs: list[list[Any]] = []

    def bind_tools(self, tools, **kwargs):
        self.bound_tools.extend(tools)
        return self

    async def ainvoke(self, input, *args, **kwargs):
        self.seen_inputs.append(list(input))
        return await super().ainvoke(input, *args, **kwargs)

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        reply = next(self.messages)
        words = reply.content.split(" ") if reply.content else []
        chunks = [AIMessageChunk(content=w if i == 0 else f" {w}") for i, w in enumerate(words)]
        if reply.tool_calls:
            chunks.append(
                AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        {"name": c["name"], "args": json.dumps(c["args"]), "id": c["id"], "index": i}
                        for i, c in enumerate(reply.tool_calls)
                    ],
                )
            )
        # Providers report token usage on the last chunk.
        chunks.append(
            AIMessageChunk(
                content="",
                usage_metadata={"input_tokens": 40, "output_tokens": 8, "total_tokens": 48},
                response_metadata={"model_name": "gemini-test"},
            )
        )
        for chunk in chunks:
            generation = ChatGenerationChunk(message=chunk)
            if run_manager:
                run_manager.on_llm_new_token(chunk.text, chunk=generation)
            yield generation


def scripted_model(*replies: AIMessage) -> ScriptedChatModel:
    return ScriptedChatModel(messages=iter(replies), bound_tools=[], seen_inputs=[])


@pytest.fixture
def trends_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    async def fake_trends(args: TrendingTermsInput) -> ToolOutput:
        calls.append(args.geo)
        return ToolOutput("1. Cup final", (Source("Final report", "https://bbc.test/1"),))

    async def enabled_tools() -> list[AgentTool]:
        return [AgentTool("get_trending_terms", "Trending searches.", TrendingTermsInput, fake_trends)]

    monkeypatch.setattr(gemini_agent, "get_enabled_tools", enabled_tools)
    return calls


def text_of(events: list[dict[str, Any]]) -> str:
    return "".join(e["content"] for e in events if e["type"] == "token")


@pytest.mark.parametrize("provider", ["gemini", "anthropic"])
async def test_dispatches_to_configured_provider(monkeypatch: pytest.MonkeyPatch, provider: str):
    monkeypatch.setattr(settings, "llm_provider", provider)
    monkeypatch.setattr(agent_service, "stream_gemini", lambda m, h: scripted({"type": "token", "content": "gemini"}))
    monkeypatch.setattr(agent_service, "stream_claude", lambda m, h: scripted({"type": "token", "content": "claude"}))

    events = [e async for e in agent_service.stream_agent_async("hi", [])]

    assert events == [{"type": "token", "content": "claude" if provider == "anthropic" else "gemini"}]


async def test_invoke_collects_answer_and_finished_tool_calls(monkeypatch: pytest.MonkeyPatch):
    end = {"type": "tool_end", "id": "c1", "tool": "get_trending_terms", "input": {}, "sources": []}
    monkeypatch.setattr(
        agent_service,
        "stream_agent_async",
        lambda m, h: scripted(
            {"type": "tool_start", "id": "c1", "tool": "get_trending_terms"},
            end,
            {"type": "token", "content": "Top: "},
            {"type": "token", "content": "cup final "},
        ),
    )
    assert await agent_service.invoke_agent_async("trends?", []) == ("Top: cup final", [end])
    assert await agent_service.invoke_agent_async("   ", []) == ("Please provide a message.", [])


async def test_gemini_graph_runs_tool_then_streams_answer(trends_calls):
    model = scripted_model(
        AIMessage(content="", tool_calls=[{"name": "get_trending_terms", "args": {"geo": "UK"}, "id": "call_1"}]),
        AIMessage(content="The cup final is trending."),
    )

    events = [e async for e in gemini_agent.stream_gemini("What's trending in the UK?", [], llm=model)]

    assert trends_calls == ["GB"]
    usage = {"type": "usage", "model": "gemini-test", "input_tokens": 40, "output_tokens": 8}
    assert [e["type"] for e in events[:3]] == ["usage", "tool_start", "tool_end"]
    assert events[0] == usage
    assert events[1] == {"type": "tool_start", "id": "call_1", "tool": "get_trending_terms"}
    assert events[2]["sources"] == [{"title": "Final report", "url": "https://bbc.test/1"}]
    assert events[-1] == usage  # the answering call's usage arrives after its text
    assert text_of(events) == "The cup final is trending."
    assert model.bound_tools[0]["function"]["name"] == "get_trending_terms"
    # The second model call sees the tool result.
    tool_message = model.seen_inputs[1][-1]
    assert isinstance(tool_message, ToolMessage)
    assert tool_message.content == "1. Cup final"


async def test_gemini_invalid_tool_input_is_reported_to_the_model(trends_calls):
    model = scripted_model(
        AIMessage(content="", tool_calls=[{"name": "get_trending_terms", "args": {"geo": "Narnia"}, "id": "call_1"}]),
        AIMessage(content="Which country?"),
    )

    events = [e async for e in gemini_agent.stream_gemini("trends in Narnia", [], llm=model)]

    assert trends_calls == []
    [end] = [e for e in events if e["type"] == "tool_end"]
    assert end["is_error"] is True
    tool_message = model.seen_inputs[1][-1]
    assert end["output"] == tool_message.content
    assert tool_message.status == "error"
    assert "two-letter country code" in tool_message.content


async def test_gemini_stops_at_max_iterations(trends_calls, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "agent_max_iterations", 2)
    loop = [
        AIMessage(content="", tool_calls=[{"name": "get_trending_terms", "args": {}, "id": f"call_{i}"}])
        for i in range(5)
    ]

    events = [e async for e in gemini_agent.stream_gemini("loop", [], llm=scripted_model(*loop))]

    assert "maximum number of tool steps" in text_of(events)


async def test_gemini_failure_becomes_friendly_message(trends_calls):
    class Broken(ScriptedChatModel):
        async def ainvoke(self, input, *args, **kwargs):
            raise RuntimeError("429 quota exceeded")

    events = [e async for e in gemini_agent.stream_gemini("hi", [], llm=Broken(messages=iter([])))]

    assert text_of(events) == "Service is temporarily busy. Please try again in a moment."


def test_history_conversion_skips_empty_and_unknown_roles():
    messages = gemini_agent.history_to_messages(
        [
            {"role": "user", "content": "q"},
            {"role": "assistant", "content": ""},
            {"role": "system", "content": "x"},
            {"role": "assistant", "content": "a"},
        ]
    )
    assert [(m.type, m.content) for m in messages] == [("human", "q"), ("ai", "a")]
