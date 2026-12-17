"""
Agent entry point: runs one user turn on the configured LLM provider.

    LLM_PROVIDER=gemini     LangChain tool-calling agent on Gemini
    LLM_PROVIDER=anthropic  Claude tool loop on the official Anthropic SDK

Both providers get the same tools (app.services.agent.tools) and the same system
prompt, and stream the same events:
    {"type": "token", "content": "..."}
    {"type": "tool_start", "tool": "<name>"}
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Sequence
from typing import Any

from app.core import settings
from app.services.agent.anthropic_agent import stream_claude
from app.services.agent.prompts import AGENT_SYSTEM_PROMPT, PLAIN_CHAT_SYSTEM_PROMPT
from app.services.agent.tools import AgentTool, describe_validation_error, get_enabled_tools

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# Gemini (LangChain)
# -----------------------------------------------------------------------------

# Gemini 3 models require thought_signature on function calls; LangChain does not
# preserve it when replaying history, so tool calling fails with a 400. Use a model
# that works with tool calling instead.
GEMINI_MODEL_TOOL_SAFE = "gemini-2.5-flash"


def _gemini_model() -> str:
    model = (settings.gemini_model or "").strip()
    if not model:
        return GEMINI_MODEL_TOOL_SAFE
    if model.lower().startswith("gemini-3"):
        logger.warning(
            "Gemini 3 models need thought_signature for tool calls, which LangChain does "
            "not support yet. Using %s for the agent instead.",
            GEMINI_MODEL_TOOL_SAFE,
        )
        return GEMINI_MODEL_TOOL_SAFE
    return model


def _langchain_tool(tool: AgentTool) -> Any:
    from langchain_core.tools import StructuredTool

    async def _call(**kwargs: Any) -> str:
        return await tool.call(kwargs)

    return StructuredTool.from_function(
        coroutine=_call,
        name=tool.name,
        description=tool.description,
        args_schema=tool.args_model,
        # Bad input or a failing tool becomes an observation the model can react to.
        handle_validation_error=describe_validation_error,
        handle_tool_error=True,
    )


def _create_gemini_agent() -> Any:
    """AgentExecutor with the enabled tools, or a plain chat chain if there are none."""
    from langchain.agents import AgentExecutor, create_tool_calling_agent
    from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
    from langchain_google_genai import ChatGoogleGenerativeAI

    llm = ChatGoogleGenerativeAI(
        model=_gemini_model(),
        google_api_key=settings.gemini_api_key or "dummy",
        temperature=0.2,
        max_output_tokens=2048,
        streaming=True,
    )
    tools = [_langchain_tool(t) for t in get_enabled_tools()]

    if not tools:
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", PLAIN_CHAT_SYSTEM_PROMPT),
                MessagesPlaceholder(variable_name="chat_history", optional=True),
                ("human", "{input}"),
            ]
        )
        return prompt | llm

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", AGENT_SYSTEM_PROMPT),
            MessagesPlaceholder(variable_name="chat_history", optional=True),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ]
    )
    agent = create_tool_calling_agent(llm, tools, prompt)
    return AgentExecutor(
        agent=agent,
        tools=tools,
        max_iterations=settings.agent_max_iterations,
        max_execution_time=float(settings.agent_timeout_seconds),
        handle_parsing_errors=True,
        verbose=settings.debug,
    )


_gemini_agent: Any = None


def get_gemini_agent() -> Any:
    """Shared Gemini agent (or fallback chain), created on first use."""
    global _gemini_agent
    if _gemini_agent is None:
        _gemini_agent = _create_gemini_agent()
    return _gemini_agent


def _messages_to_langchain(history: Sequence[dict[str, str]]) -> list[Any]:
    """Convert [{"role": "user"|"assistant", "content": "..."}] to LangChain messages."""
    from langchain_core.messages import AIMessage, HumanMessage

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


def _extract_text(content: Any) -> str:
    """
    Plain text from a LangChain chunk's content.

    Gemini returns a list of part dicts, e.g. [{'type': 'text', 'text': 'Hello'}];
    other models return a string.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, dict):
                text = part.get("text", "")
                if text:
                    parts.append(str(text))
            elif isinstance(part, str):
                parts.append(part)
        return "".join(parts)
    return str(content) if content else ""


def _gemini_error_message(exc: Exception) -> str:
    msg = str(exc).lower()
    if "rate" in msg or "quota" in msg or "429" in msg:
        return "Service is temporarily busy. Please try again in a moment."
    if "timeout" in msg or "deadline" in msg:
        return "The request took too long. Please try a shorter question or try again later."
    return "Something went wrong while answering. Please try again."


async def stream_gemini(
    user_message: str,
    chat_history: Sequence[dict[str, str]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream a Gemini agent turn via LangChain astream_events (v2)."""
    from langchain.agents import AgentExecutor

    agent = get_gemini_agent()
    inp: dict[str, Any] = {"input": (user_message or "").strip()}
    if chat_history:
        inp["chat_history"] = _messages_to_langchain(chat_history)

    try:
        if isinstance(agent, AgentExecutor):
            async for event in agent.astream_events(inp, version="v2"):
                kind = event.get("event", "")
                if kind == "on_tool_start":
                    if event.get("name"):
                        yield {"type": "tool_start", "tool": event["name"]}
                elif kind == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk")
                    if chunk is None or getattr(chunk, "tool_call_chunks", None):
                        continue  # tool-call deltas are not user-facing text
                    token = _extract_text(getattr(chunk, "content", chunk))
                    if token:
                        yield {"type": "token", "content": token}
        else:
            async for chunk in agent.astream(inp):
                token = _extract_text(getattr(chunk, "content", chunk))
                if token:
                    yield {"type": "token", "content": token}
    except Exception as e:  # noqa: BLE001 - every failure ends the turn with a message
        logger.exception("Gemini agent failed: %s", e)
        yield {"type": "token", "content": _gemini_error_message(e)}


# -----------------------------------------------------------------------------
# Public API
# -----------------------------------------------------------------------------


async def stream_agent_async(
    user_message: str,
    chat_history: Sequence[dict[str, str]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream one agent turn on the configured provider."""
    if settings.llm_provider == "anthropic":
        stream = stream_claude(user_message, chat_history)
    else:
        stream = stream_gemini(user_message, chat_history)
    async for event in stream:
        yield event


async def invoke_agent_async(
    user_message: str,
    chat_history: Sequence[dict[str, str]] | None = None,
) -> str:
    """Run one agent turn and return the full answer (the stream, collected)."""
    if not (user_message or "").strip():
        return "Please provide a message."
    parts = [
        event["content"] async for event in stream_agent_async(user_message, chat_history) if event["type"] == "token"
    ]
    return "".join(parts).strip()
