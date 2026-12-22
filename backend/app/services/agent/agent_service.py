"""
Agent entry point: runs one user turn on the configured LLM provider.

    LLM_PROVIDER=anthropic  Claude tool loop on the official Anthropic SDK
    LLM_PROVIDER=gemini     LangGraph agent on LangChain's Gemini chat model

Both providers get the same tools and system prompt, and stream the same events
(app.services.agent.events).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from app.core import settings
from app.services.agent.anthropic_agent import stream_claude
from app.services.agent.gemini_agent import stream_gemini


def stream_agent_async(
    user_message: str,
    chat_history: Sequence[dict[str, str]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream one agent turn on the configured provider."""
    if settings.llm_provider == "anthropic":
        return stream_claude(user_message, chat_history)
    return stream_gemini(user_message, chat_history)


async def invoke_agent_async(
    user_message: str,
    chat_history: Sequence[dict[str, str]] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Run one agent turn; return the full answer and the finished tool calls."""
    if not (user_message or "").strip():
        return "Please provide a message.", []
    parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    async for event in stream_agent_async(user_message, chat_history):
        if event["type"] == "token":
            parts.append(event["content"])
        elif event["type"] == "tool_end":
            tool_calls.append(event)
    return "".join(parts).strip(), tool_calls
