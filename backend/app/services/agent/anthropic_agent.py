"""
Claude agent: a streamed tool-calling loop on the official Anthropic Python SDK.

Yields the same events as the Gemini agent, so the chat service and the UI don't
care which provider is running:
    {"type": "token", "content": "..."}       answer text, as it streams
    {"type": "tool_start", "tool": "<name>"}  the model started calling a tool

Notes on the request shape (current Claude models):
- The message list is only ever appended to within a turn (assistant content is
  echoed back unchanged, tool results follow), and the system prompt and tools are
  fixed per turn, so thinking blocks stay valid across tool calls.
- Earlier turns are replayed as plain text from the database; dropping all of an
  earlier turn's thinking is allowed.
- Server-side refusal fallback is opt-in and on by default for models that support it.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, AsyncIterator, Optional, Sequence

import anthropic
from pydantic import ValidationError

from app.core import settings
from app.services.agent.prompts import AGENT_SYSTEM_PROMPT, PLAIN_CHAT_SYSTEM_PROMPT
from app.services.agent.tools import AgentTool, describe_validation_error, get_enabled_tools

logger = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept server-side `fallbacks: "default"`.
_FALLBACK_MODELS = {
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-fable-5-1",
    "claude-fable-5-2",
}
# Consecutive unparseable tool-input retries allowed for one model turn.
_MAX_JSON_RETRIES = 2

_client: Optional[anthropic.AsyncAnthropic] = None


def get_client() -> anthropic.AsyncAnthropic:
    """Shared async client. With no key in settings, the SDK resolves credentials itself."""
    global _client
    if _client is None:
        api_key = (settings.anthropic_api_key or "").strip()
        _client = anthropic.AsyncAnthropic(api_key=api_key) if api_key else anthropic.AsyncAnthropic()
    return _client


def tool_definitions(tools: Sequence[AgentTool]) -> list[dict[str, Any]]:
    """Anthropic tool definitions built from the shared registry."""
    return [
        {
            "name": t.name,
            "description": t.description,
            "input_schema": t.args_model.model_json_schema(),
            # Stream tool input as it is generated. The server then skips input
            # validation, so every input is validated with the Pydantic model.
            "eager_input_streaming": True,
        }
        for t in tools
    ]


def history_to_messages(history: Sequence[dict[str, str]]) -> list[dict[str, Any]]:
    """DB history -> Messages API turns. The first turn must come from the user."""
    out: list[dict[str, Any]] = []
    for h in history:
        role = (h.get("role") or "").strip().lower()
        content = (h.get("content") or "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        if not out and role != "user":
            continue  # a history window can start mid-conversation on an assistant turn
        out.append({"role": role, "content": content})
    return out


def echo_content(content: Sequence[Any]) -> list[Any]:
    """
    Assistant content to append to the history for the next request.

    Without a refusal fallback this is the content unchanged. After a mid-output
    fallback, blocks before the last `fallback` block are echoed only if they are
    text (or fallback markers); thinking and tool_use from the declined attempt are
    left out. The fallback blocks keep their positions.
    """
    last_fallback = max((i for i, b in enumerate(content) if b.type == "fallback"), default=-1)
    if last_fallback < 0:
        return list(content)
    return [
        b
        for i, b in enumerate(content)
        if i >= last_fallback or b.type in ("text", "fallback")
    ]


def _request_params(tools: Sequence[AgentTool]) -> dict[str, Any]:
    model = settings.anthropic_model
    params: dict[str, Any] = {
        "model": model,
        "max_tokens": settings.anthropic_max_tokens,
        "system": AGENT_SYSTEM_PROMPT if tools else PLAIN_CHAT_SYSTEM_PROMPT,
        "output_config": {"effort": settings.anthropic_effort},
    }
    if tools:
        params["tools"] = tool_definitions(tools)
    if settings.anthropic_refusal_fallback and model in _FALLBACK_MODELS:
        params["betas"] = [FALLBACK_BETA]
        params["fallbacks"] = "default"
    return params


async def _run_tool(tool: Optional[AgentTool], block: Any) -> dict[str, Any]:
    """Run one tool_use block and return its tool_result block."""
    result: dict[str, Any] = {"type": "tool_result", "tool_use_id": block.id}
    if tool is None:
        return {**result, "is_error": True, "content": f"Unknown tool: {block.name}"}
    if not isinstance(block.input, dict):
        return {**result, "is_error": True, "content": json.dumps({"INVALID_JSON": str(block.input)})}
    try:
        return {**result, "content": await tool.call(block.input)}
    except ValidationError as e:
        return {**result, "is_error": True, "content": describe_validation_error(e)}
    except Exception as e:  # the tool itself failed; let the model recover
        logger.warning("Tool %s failed: %s", block.name, str(e)[:200])
        return {**result, "is_error": True, "content": f"{block.name} failed: {type(e).__name__}"}


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, (anthropic.RateLimitError, anthropic.OverloadedError)):
        return "Service is temporarily busy. Please try again in a moment."
    if isinstance(exc, anthropic.AuthenticationError):
        return "The AI provider rejected the server's credentials. Please contact the site owner."
    if isinstance(exc, (anthropic.APITimeoutError, TimeoutError)):
        return "The request took too long. Please try a shorter question or try again later."
    if isinstance(exc, anthropic.APIConnectionError):
        return "Couldn't reach the AI provider. Please try again."
    return "Something went wrong while answering. Please try again."


async def stream_claude(
    user_message: str,
    chat_history: Optional[Sequence[dict[str, str]]] = None,
) -> AsyncIterator[dict[str, Any]]:
    """Run the Claude tool loop for one user turn, streaming answer tokens and tool activity."""
    tools = get_enabled_tools()
    tools_by_name = {t.name: t for t in tools}
    params = _request_params(tools)
    messages = history_to_messages(chat_history or [])
    messages.append({"role": "user", "content": (user_message or "").strip()})

    client = get_client()
    deadline = time.monotonic() + settings.agent_timeout_seconds
    produced_text = False
    json_retries = 0
    steps = 0

    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("agent turn exceeded its time limit")
            if steps >= settings.agent_max_iterations:
                yield {
                    "type": "token",
                    "content": "\n\n(Stopped after the maximum number of tool steps.)",
                }
                return

            try:
                async with client.with_options(timeout=remaining).beta.messages.stream(
                    **params, messages=messages
                ) as stream:
                    async for event in stream:
                        if event.type == "text" and event.text:
                            produced_text = True
                            yield {"type": "token", "content": event.text}
                        elif (
                            event.type == "content_block_start"
                            and event.content_block.type == "tool_use"
                        ):
                            yield {"type": "tool_start", "tool": event.content_block.name}
                    response = await stream.get_final_message()
                json_retries = 0
            except ValueError:
                # Tool-input JSON the SDK could not parse at all. The tool_use block
                # never completed, so there is nothing to answer: re-issue the turn.
                json_retries += 1
                if json_retries > _MAX_JSON_RETRIES:
                    raise
                continue

            steps += 1
            usage = response.usage
            logger.info(
                "claude step %d: model=%s stop=%s in=%s out=%s",
                steps, response.model, response.stop_reason,
                usage.input_tokens, usage.output_tokens,
            )

            # Refusal: whatever streamed is final. Check before reading content.
            if response.stop_reason == "refusal":
                if not produced_text:
                    yield {
                        "type": "token",
                        "content": "I can't help with that request. Try rephrasing it, or ask something else.",
                    }
                return

            content = echo_content(response.content)

            if response.stop_reason == "pause_turn":
                messages.append({"role": "assistant", "content": content})
                continue

            tool_uses = [b for b in content if b.type == "tool_use"]
            if not tool_uses:
                return  # end_turn (or a text answer cut off at max_tokens): done

            if response.stop_reason == "max_tokens":
                # A truncated tool input parses as a valid partial object; never run it.
                yield {"type": "token", "content": "\n\n(The response was cut off before a tool call finished.)"}
                return

            results = await asyncio.gather(
                *(_run_tool(tools_by_name.get(b.name), b) for b in tool_uses)
            )
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": list(results)})
    except Exception as e:  # noqa: BLE001 - every failure ends the turn with a message
        logger.exception("Claude agent failed: %s", e)
        prefix = "\n\n" if produced_text else ""
        yield {"type": "token", "content": prefix + _friendly_error(e)}
