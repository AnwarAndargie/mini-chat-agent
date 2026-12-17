"""Request ids, structured logs and per-turn metrics."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter, RequestIdFilter, TextFormatter, request_id_var
from app.main import app
from app.middleware.request_context import resolve_request_id
from app.services.turn_metrics import TurnMetrics


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_record(msg: str = "turn complete", **extra) -> logging.LogRecord:
    record = logging.makeLogRecord({"name": "app.test", "levelname": "INFO", "msg": msg, **extra})
    RequestIdFilter().filter(record)
    return record


def test_response_carries_a_generated_request_id():
    res = TestClient(app).get("/")
    assert len(res.headers["x-request-id"]) == 32


def test_a_valid_incoming_request_id_is_kept():
    res = TestClient(app).get("/", headers={"X-Request-ID": "edge-123"})
    assert res.headers["x-request-id"] == "edge-123"


@pytest.mark.parametrize("incoming", [None, "", "has spaces", "x" * 129, "bad\nheader"])
def test_unsafe_request_ids_are_replaced(incoming):
    assert resolve_request_id(incoming) != incoming
    assert len(resolve_request_id(incoming)) == 32


def test_json_logs_include_request_id_and_extra_fields():
    token = request_id_var.set("req-1")
    try:
        record = make_record(latency_ms=812, tool_calls=2)
    finally:
        request_id_var.reset(token)

    entry = json.loads(JsonFormatter().format(record))

    assert entry["request_id"] == "req-1"
    assert entry["message"] == "turn complete"
    assert (entry["latency_ms"], entry["tool_calls"]) == (812, 2)


def test_text_logs_append_extra_fields():
    line = TextFormatter().format(make_record(latency_ms=812))
    assert "[-] app.test: turn complete latency_ms=812" in line


def test_turn_metrics_from_events():
    clock = FakeClock()
    metrics = TurnMetrics(provider="gemini", clock=clock)

    clock.now = 0.5
    metrics.observe({"type": "usage", "model": "gemini-2.5-flash", "input_tokens": 50, "output_tokens": 5})
    metrics.observe({"type": "tool_end", "is_error": False})
    metrics.observe({"type": "tool_end", "is_error": True})
    clock.now = 1.2
    metrics.observe({"type": "token", "content": ""})  # empty tokens don't count as the first token
    clock.now = 1.25
    metrics.observe({"type": "token", "content": "Hi"})
    metrics.observe({"type": "usage", "model": "gemini-2.5-flash", "input_tokens": 80, "output_tokens": 30})
    clock.now = 2.0

    assert metrics.summary() == {
        "provider": "gemini",
        "model": "gemini-2.5-flash",
        "latency_ms": 2000,
        "time_to_first_token_ms": 1250,
        "model_calls": 2,
        "input_tokens": 130,
        "output_tokens": 35,
        "tool_calls": 2,
        "tool_errors": 1,
    }


def test_turn_without_text_has_no_time_to_first_token():
    assert TurnMetrics(provider="anthropic").summary()["time_to_first_token_ms"] is None
