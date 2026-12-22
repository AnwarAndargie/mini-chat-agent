"""
Gemini agent: an explicit LangGraph state machine on LangChain's Gemini chat model.

    START -> model --(tool calls?)--> tools -> model ... --(no tool calls)--> END

The graph is built per turn from the currently enabled tools (MCP tools can
appear or disappear with the server). It streams the same events as the Claude
agent (app.services.agent.events): answer tokens come from LangGraph's
"messages" stream, tool events from the tools node through the "custom" stream.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Sequence
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.config import get_stream_writer
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

from app.core import settings
from app.services.agent import events
from app.services.agent.prompts import AGENT_SYSTEM_PROMPT, PLAIN_CHAT_SYSTEM_PROMPT
from app.services.agent.tools import AgentTool, execute, get_enabled_tools

logger = logging.getLogger(__name__)

MODEL_NODE = "model"
TOOLS_NODE = "tools"

_llm: Any = None


def get_llm() -> Any:
    """Shared Gemini chat model, created on first use."""
    global _llm
    if _llm is None:
        _llm = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.gemini_api_key or None,
            timeout=float(settings.agent_timeout_seconds),
            max_retries=2,
        )
    return _llm


def tool_schemas(tools: Sequence[AgentTool]) -> list[dict[str, Any]]:
    """Function declarations built from the shared registry."""
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.input_schema},
        }
        for t in tools
    ]


def history_to_messages(history: Sequence[dict[str, str]]) -> list[Any]:
    """DB history -> LangChain messages (empty and unknown-role messages are skipped)."""
    out: list[Any] = []
    for h in history:
        role = (h.get("role") or "").strip().lower()
        content = (h.get("content") or "").strip()
        if not content:
            continue
        if role == "user":
            out.append(HumanMessage(content=content))
        elif role == "assistant":
            out.append(AIMessage(content=content))
    return out


def build_graph(llm: Any, tools: Sequence[AgentTool]) -> Any:
    """Compile the model/tools loop for this set of tools."""
    tools_by_name = {t.name: t for t in tools}
    model = llm.bind_tools(tool_schemas(tools)) if tools else llm
    system = SystemMessage(content=AGENT_SYSTEM_PROMPT if tools else PLAIN_CHAT_SYSTEM_PROMPT)

    async def call_model(state: MessagesState) -> dict[str, Any]:
        response = await model.ainvoke([system, *state["messages"]])
        if usage := getattr(response, "usage_metadata", None):
            model_name = response.response_metadata.get("model_name") or settings.gemini_model
            get_stream_writer()(events.usage(model_name, usage["input_tokens"], usage["output_tokens"]))
        return {"messages": [response]}

    async def call_tools(state: MessagesState) -> dict[str, Any]:
        write = get_stream_writer()
        calls = state["messages"][-1].tool_calls
        for call in calls:
            write(events.tool_start(call["id"], call["name"]))

        async def run(call: dict[str, Any]) -> tuple[Any, int]:
            started = time.monotonic()
            output = await execute(tools_by_name.get(call["name"]), call["name"], call["args"])
            return output, int((time.monotonic() - started) * 1000)

        runs = await asyncio.gather(*(run(call) for call in calls))
        replies = []
        for call, (output, duration_ms) in zip(calls, runs, strict=True):
            write(events.tool_end(call["id"], call["name"], call["args"], output, duration_ms))
            replies.append(
                ToolMessage(
                    content=output.content,
                    tool_call_id=call["id"],
                    name=call["name"],
                    status="error" if output.is_error else "success",
                )
            )
        return {"messages": replies}

    def route(state: MessagesState) -> str:
        return TOOLS_NODE if getattr(state["messages"][-1], "tool_calls", None) else END

    graph = StateGraph(MessagesState)
    graph.add_node(MODEL_NODE, call_model)
    graph.add_node(TOOLS_NODE, call_tools)
    graph.add_edge(START, MODEL_NODE)
    graph.add_conditional_edges(MODEL_NODE, route, [TOOLS_NODE, END])
    graph.add_edge(TOOLS_NODE, MODEL_NODE)
    return graph.compile()


def _error_message(exc: Exception) -> str:
    msg = str(exc).lower()
    if "rate" in msg or "quota" in msg or "429" in msg:
        return "Service is temporarily busy. Please try again in a moment."
    if isinstance(exc, TimeoutError) or "timeout" in msg or "deadline" in msg:
        return "The request took too long. Please try a shorter question or try again later."
    return "Something went wrong while answering. Please try again."


async def stream_gemini(
    user_message: str,
    chat_history: Sequence[dict[str, str]] | None = None,
    *,
    llm: Any = None,
) -> AsyncIterator[dict[str, Any]]:
    """Run the Gemini graph for one user turn, streaming answer tokens and tool activity."""
    graph = build_graph(llm or get_llm(), await get_enabled_tools())
    messages = [*history_to_messages(chat_history or []), HumanMessage(content=(user_message or "").strip())]
    # Each step is a model call plus a tools call.
    config = {"recursion_limit": 2 * settings.agent_max_iterations + 1}
    deadline = time.monotonic() + settings.agent_timeout_seconds
    produced_text = False

    try:
        async for mode, data in graph.astream({"messages": messages}, config, stream_mode=["messages", "custom"]):
            if time.monotonic() > deadline:
                raise TimeoutError("agent turn exceeded its time limit")
            if mode == "custom":
                yield data
                continue
            chunk, metadata = data
            if metadata.get("langgraph_node") != MODEL_NODE:
                continue
            text = chunk.text
            if text:
                produced_text = True
                yield events.token(text)
    except GraphRecursionError:
        yield events.token("\n\n(Stopped after the maximum number of tool steps.)")
    except Exception as e:  # noqa: BLE001 - every failure ends the turn with a message
        logger.exception("Gemini agent failed: %s", e)
        prefix = "\n\n" if produced_text else ""
        yield events.token(prefix + _error_message(e))
