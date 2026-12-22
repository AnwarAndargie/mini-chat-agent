"""
Events an agent turn emits, shared by every LLM provider.

    {"type": "token", "content": "..."}                      answer text, as it streams
    {"type": "tool_start", "id": "...", "tool": "<name>"}    the model began a tool call
    {"type": "tool_end", "id": "...", "tool": "<name>",      the tool finished
     "input": {...}, "is_error": bool, "sources": [...],
     "trends": [...], "duration_ms": int, "output": "..."}
    {"type": "usage", "model": "...",                        one model call's token usage
     "input_tokens": int, "output_tokens": int}

Usage events are for metrics; the chat service does not forward them to the client.
A tool_end's `output` is the text the model received (for evals and debugging); the
chat service strips it before the event reaches the client or the database.
"""

from __future__ import annotations

from typing import Any

from app.services.agent.tools import ToolOutput

AgentEvent = dict[str, Any]


def token(text: str) -> AgentEvent:
    return {"type": "token", "content": text}


def tool_start(call_id: str, tool: str) -> AgentEvent:
    return {"type": "tool_start", "id": call_id, "tool": tool}


def tool_end(call_id: str, tool: str, arguments: Any, output: ToolOutput, duration_ms: int) -> AgentEvent:
    return {
        "type": "tool_end",
        "id": call_id,
        "tool": tool,
        "input": arguments if isinstance(arguments, dict) else {},
        "is_error": output.is_error,
        "sources": [s.to_dict() for s in output.sources],
        "trends": [t.to_dict() for t in output.trends],
        "duration_ms": duration_ms,
        "output": output.content,
    }


def usage(model: str, input_tokens: int, output_tokens: int) -> AgentEvent:
    return {"type": "usage", "model": model, "input_tokens": input_tokens, "output_tokens": output_tokens}
