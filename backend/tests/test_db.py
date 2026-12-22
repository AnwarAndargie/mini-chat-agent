"""Supabase clients over a mocked HTTP transport: URLs, headers and per-user isolation."""

from __future__ import annotations

import json
from uuid import uuid4

import httpx
import pytest

from app.services import auth_service
from app.services.db import Conversation, Message, get_db, supabase_client

USER_ID = uuid4()


@pytest.fixture
def supabase(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """Route the shared connection pool to a fake Supabase that records requests."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/auth/v1/token":
            return httpx.Response(
                200,
                json={
                    "access_token": "user-access-token",
                    "refresh_token": "r",
                    "expires_in": 3600,
                    "expires_at": 4102444800,
                    "token_type": "bearer",
                    "user": {
                        "id": str(USER_ID),
                        "email": "user@example.com",
                        "aud": "authenticated",
                        "app_metadata": {},
                        "user_metadata": {},
                        "created_at": "2026-01-01T00:00:00Z",
                    },
                },
            )
        if request.url.path == "/auth/v1/logout":
            return httpx.Response(204)
        if request.method == "POST":
            return httpx.Response(201, json=[{"id": "m1", **json.loads(request.content)}])
        return httpx.Response(200, json=[{"id": "c1", "role": "user", "content": "hi", "conversations": {}}])

    monkeypatch.setattr(supabase_client.settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(supabase_client.settings, "supabase_key", "anon-key")
    monkeypatch.setattr(supabase_client, "_http_client", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return requests


async def test_queries_run_as_the_user_whose_token_is_given(supabase):
    alice, bob = Conversation(get_db("alice-token")), Conversation(get_db("bob-token"))

    await alice.get_by_user_id(USER_ID, limit=5)
    await bob.get_by_id(uuid4(), USER_ID)

    first, second = supabase
    assert str(first.url).startswith("https://proj.supabase.co/rest/v1/conversations?")
    assert first.url.params["limit"] == "5"
    assert first.headers["authorization"] == "Bearer alice-token"
    assert first.headers["apikey"] == "anon-key"
    # The shared pool never carries one user's token into another's request.
    assert second.headers["authorization"] == "Bearer bob-token"


async def test_message_rows_are_inserted_and_join_data_stripped(supabase):
    repo = Message(get_db("tok"))

    created = await repo.create(uuid4(), USER_ID, "assistant", "hello", tool_calls=[{"tool": "x"}], metadata={"a": 1})
    history = await repo.get_conversation_history_for_agent(uuid4(), USER_ID)

    assert created["tool_calls"] == [{"tool": "x"}]
    assert history == [{"role": "user", "content": "hi"}]
    assert supabase[1].url.params["select"] == "*,conversations!inner(user_id)"


async def test_sign_in_returns_a_session_and_sign_out_revokes_it(supabase):
    session = await auth_service.sign_in("user@example.com", "password123")
    await auth_service.sign_out(session.access_token)

    assert (session.user_id, session.access_token) == (USER_ID, "user-access-token")
    sign_in, sign_out = supabase
    assert sign_in.url.params["grant_type"] == "password"
    assert sign_out.url.path == "/auth/v1/logout"
    assert sign_out.headers["authorization"] == "Bearer user-access-token"
