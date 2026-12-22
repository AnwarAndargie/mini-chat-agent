"""Test doubles: Messages API SSE bodies and an in-memory Anthropic API."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx2


def sse(*events: dict[str, Any]) -> bytes:
    """Encode Messages API stream events as a server-sent-events body."""
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def message_stream(
    blocks: list[dict[str, Any]],
    stop_reason: str = "end_turn",
    model: str = "claude-opus-5-5",
) -> bytes:
    """
    A complete streamed message. Each block is a content block in final form:
    text blocks stream their text, tool_use blocks stream their input as JSON,
    thinking blocks stream their signature; other blocks arrive whole.
    """
    events: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 12, "output_tokens": 1},
            },
        }
    ]
    for i, block in enumerate(blocks):
        kind = block["type"]
        if kind == "text":
            events.append({"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}})
            for word in block["text"].split(" "):
                piece = word if word == block["text"].split(" ")[0] else " " + word
                events.append(
                    {"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": piece}}
                )
        elif kind == "tool_use":
            start = {**block, "input": {}}
            events.append({"type": "content_block_start", "index": i, "content_block": start})
            events.append(
                {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"])},
                }
            )
        elif kind == "thinking":
            events.append(
                {
                    "type": "content_block_start",
                    "index": i,
                    "content_block": {"type": "thinking", "thinking": "", "signature": ""},
                }
            )
            events.append(
                {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": "signature_delta", "signature": block["signature"]},
                }
            )
        else:
            events.append({"type": "content_block_start", "index": i, "content_block": block})
        events.append({"type": "content_block_stop", "index": i})
    events.append(
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 20},
        }
    )
    events.append({"type": "message_stop"})
    return sse(*events)


class FakeAnthropicAPI:
    """Serves queued responses to POST /v1/messages and records every request."""

    def __init__(self) -> None:
        self.responses: list[Callable[[], httpx2.Response]] = []
        self.requests: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []

    def stream(self, body: bytes) -> None:
        self.responses.append(lambda: httpx2.Response(200, content=body, headers={"content-type": "text/event-stream"}))

    def message(
        self, content: list[dict[str, Any]], stop_reason: str = "end_turn", model: str = "claude-opus-5-5"
    ) -> None:
        """A non-streamed Messages API response."""
        payload = {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 50, "output_tokens": 10},
        }
        self.responses.append(lambda: httpx2.Response(200, json=payload))

    def error(self, status: int, error_type: str, message: str = "error") -> None:
        payload = {"type": "error", "error": {"type": error_type, "message": message}}
        self.responses.append(lambda: httpx2.Response(status, json=payload))

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        self.headers.append(dict(request.headers))
        if not self.responses:
            raise AssertionError("unexpected extra request to the Anthropic API")
        return self.responses.pop(0)()
