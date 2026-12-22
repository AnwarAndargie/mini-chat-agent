"""HTTP layer: auth middleware and the SSE chat endpoint."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import dependencies
from app.core import settings
from app.core.auth import SupabaseTokenVerifier
from app.core.rate_limit import SlidingWindowRateLimiter
from app.main import app
from app.routers import chat as chat_router
from app.routers import health as health_router
from tests.tokens import SUPABASE_URL, TEST_SECRET, USER_ID, make_token

AUTH = {"Authorization": f"Bearer {make_token()}"}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    verifier = SupabaseTokenVerifier(SUPABASE_URL, TEST_SECRET)
    monkeypatch.setattr(dependencies, "get_token_verifier", lambda: verifier)
    monkeypatch.setattr(dependencies, "_chat_limiter", SlidingWindowRateLimiter(limit=100, window_seconds=60))
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    return TestClient(app)


def test_root_is_public(client: TestClient):
    assert client.get("/").status_code == 200


def test_liveness_is_public_and_cheap(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    async def must_not_run():
        raise AssertionError("liveness must not touch dependencies")

    monkeypatch.setattr(health_router, "_check_supabase", must_not_run)
    monkeypatch.setattr(health_router, "_check_mcp", must_not_run)

    res = client.get("/health/live")

    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("mcp_status", "llm_key", "expected"),
    [
        ("connected", "key", "healthy"),
        ("disconnected", "key", "degraded"),
        ("connected", "", "unhealthy"),
    ],
)
def test_health_reports_dependency_status(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, mcp_status: str, llm_key: str, expected: str
):
    async def supabase_ok():
        return {"status": "connected"}

    async def mcp():
        return {"status": mcp_status}

    monkeypatch.setattr(health_router, "_check_supabase", supabase_ok)
    monkeypatch.setattr(health_router, "_check_mcp", mcp)
    monkeypatch.setattr(health_router.settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(health_router.settings, "supabase_key", "anon")
    monkeypatch.setattr(health_router.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(health_router.settings, "anthropic_api_key", llm_key)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)

    body = client.get("/health").json()

    assert body["status"] == expected
    assert body["dependencies"]["mcp"] == {"status": mcp_status}


@pytest.mark.parametrize(
    ("headers", "detail"),
    [
        ({}, "Missing authorization header"),
        ({"Authorization": "Token abc"}, "Invalid authorization header format. Expected: Bearer <token>"),
        ({"Authorization": "Bearer not-a-jwt"}, "Invalid or expired token"),
        ({"Authorization": f"Bearer {make_token(expires_in=-120)}"}, "Invalid or expired token"),
        (
            {"Authorization": f"Bearer {make_token(secret='another-projects-secret-of-sufficient-length')}"},
            "Invalid or expired token",
        ),
    ],
)
def test_chat_requires_valid_bearer_token(client: TestClient, headers: dict, detail: str):
    res = client.get("/chat/conversations", headers=headers)
    assert res.status_code == 401
    assert res.json() == {"detail": detail}
    assert res.headers["www-authenticate"] == "Bearer"


def test_me_returns_the_token_user(client: TestClient):
    res = client.get("/auth/me", headers=AUTH)
    assert res.json() == {"user_id": str(USER_ID), "email": "user@example.com"}


def test_sending_messages_is_rate_limited_per_user(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(dependencies, "_chat_limiter", SlidingWindowRateLimiter(limit=1, window_seconds=60))

    async def fake_stream(**kwargs):
        yield {"type": "chunk", "content": "Hi"}

    monkeypatch.setattr(chat_router.chat_service, "send_message_stream", fake_stream)

    first = client.post("/chat/message/stream", json={"message": "one"}, headers=AUTH)
    second = client.post("/chat/message/stream", json={"message": "two"}, headers=AUTH)

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1


def test_stream_endpoint_emits_sse_events(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    seen = {}

    async def fake_stream(user_id, content, conversation_id, access_token):
        seen.update(user_id=user_id, content=content, token=access_token)
        yield {"type": "tool_start", "tool": "tavily_web_search"}
        yield {"type": "chunk", "content": "Hi"}
        yield {"type": "done", "conversation_id": "c1", "message_id": "m1", "message": {"content": "Hi"}}

    monkeypatch.setattr(chat_router.chat_service, "send_message_stream", fake_stream)

    res = client.post(
        "/chat/message/stream",
        json={"message": "hello"},
        headers=AUTH,
    )

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[len("data: ") :]) for line in res.text.split("\n\n") if line.startswith("data: ")]
    assert [e["type"] for e in events] == ["tool_start", "chunk", "done"]
    assert seen == {"user_id": USER_ID, "content": "hello", "token": AUTH["Authorization"].removeprefix("Bearer ")}


def test_stream_endpoint_reports_missing_conversation(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    async def fake_stream(**kwargs):
        raise ValueError("Conversation not found or access denied")
        yield  # pragma: no cover - makes this an async generator

    monkeypatch.setattr(chat_router.chat_service, "send_message_stream", fake_stream)

    res = client.post(
        "/chat/message/stream",
        json={"message": "hello", "conversation_id": str(uuid4())},
        headers=AUTH,
    )

    assert '"type": "error"' in res.text
    assert "not found" in res.text


def test_stream_endpoint_reports_unexpected_errors_with_request_id(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    async def fake_stream(**kwargs):
        yield {"type": "chunk", "content": "Hi"}
        raise RuntimeError("database went away")

    monkeypatch.setattr(chat_router.chat_service, "send_message_stream", fake_stream)

    res = client.post(
        "/chat/message/stream",
        json={"message": "hello"},
        headers={**AUTH, "X-Request-ID": "req-42"},
    )

    events = [json.loads(line[len("data: ") :]) for line in res.text.split("\n\n") if line.startswith("data: ")]
    assert events[-1] == {"type": "error", "detail": "Something went wrong. Please try again.", "request_id": "req-42"}
    assert "database went away" not in res.text


def test_stored_message_maps_tool_calls_metrics_and_interruption():
    stored = {
        "id": str(uuid4()),
        "conversation_id": str(uuid4()),
        "role": "assistant",
        "content": "Partial",
        "timestamp": "2026-01-01T00:00:00Z",
        "tool_calls": [
            # Stored before tool calls carried trends: the field defaults to an empty list.
            {"id": "c1", "tool": "get_top_news", "input": {}, "sources": [{"title": "T", "url": "https://x"}]},
            {"id": "c2", "tool": "get_trending_terms", "input": {}, "trends": [{"term": "snow", "volume": 200_000}]},
        ],
        "metadata": {
            "tools_used": ["get_top_news"],
            "metrics": {"provider": "gemini", "latency_ms": 900},
            "interrupted": True,
        },
    }

    message = chat_router._message_to_response(stored)

    assert message.tool_calls[0].sources[0].url == "https://x"
    assert message.tool_calls[0].trends == []
    assert message.tool_calls[1].trends[0].volume == 200_000
    assert message.metrics.latency_ms == 900
    assert message.interrupted is True


def test_malformed_optional_message_fields_are_dropped():
    stored = {
        "id": str(uuid4()),
        "conversation_id": str(uuid4()),
        "role": "assistant",
        "content": "Hi",
        "timestamp": "2026-01-01T00:00:00Z",
        "tool_calls": "not a list",
        "metadata": "not a dict",
    }

    message = chat_router._message_to_response(stored)

    assert (message.tool_calls, message.metrics, message.tools_used, message.interrupted) == (None, None, None, False)


def test_chat_is_refused_up_front_without_model_credentials(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(dependencies, "_chat_limiter", SlidingWindowRateLimiter(limit=1, window_seconds=60))

    async def must_not_run(**kwargs):
        raise AssertionError("no turn should start")
        yield  # pragma: no cover

    monkeypatch.setattr(chat_router.chat_service, "send_message_stream", must_not_run)

    for path in ("/chat/message", "/chat/message/stream", "/chat/message/stream"):
        response = client.post(path, json={"message": "hi"}, headers=AUTH)
        # 503 every time: a refused message does not use up the user's rate limit
        assert response.status_code == 503
        assert response.json()["detail"] == "The assistant is not available right now. Please try again later."
