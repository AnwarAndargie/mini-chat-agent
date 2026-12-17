"""
Events an agent turn emits, shared by every LLM provider.

    {"type": "token", "content": "..."}                      answer text, as it streams
    {"type": "tool_start", "id": "...", "tool": "<name>"}    the model began a tool call
    {"type": "tool_end", "id": "...", "tool": "<name>",      the tool finished
     "input": {...}, "is_error": bool, "sources": [...],
     "duration_ms": int}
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
        "duration_ms": duration_ms,
    }
