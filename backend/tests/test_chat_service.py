"""Chat service orchestration with in-memory repositories and a scripted agent."""

from __future__ import annotations

import itertools
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.services import chat_service
from app.services.db.messages import Message

USER_ID = uuid4()
TOOL_END = {
    "type": "tool_end",
    "id": "c1",
    "tool": "get_trending_terms",
    "input": {"geo": "GB"},
    "is_error": False,
    "sources": [{"title": "Final", "url": "https://bbc.test/1"}],
    "duration_ms": 12,
}
STORED_CALL = {k: v for k, v in TOOL_END.items() if k != "type"}
USAGE = {"type": "usage", "model": "claude-opus-5-5", "input_tokens": 100, "output_tokens": 20}
_ids = itertools.count(1)


class Store:
    def __init__(self) -> None:
        self.conversations: dict[str, dict[str, Any]] = {}
        self.messages: list[dict[str, Any]] = []


class FakeConversation:
    def __init__(self, client: Store) -> None:
        self.store = client

    def get_by_id(self, conv_id, user_id):
        conv = self.store.conversations.get(str(conv_id))
        return conv if conv and conv["user_id"] == str(user_id) else None

    def create(self, user_id, title=None):
        conv = {"id": str(uuid4()), "user_id": str(user_id), "title": title}
        self.store.conversations[conv["id"]] = conv
        return conv

    def update(self, conv_id, user_id, title=None):
        self.store.conversations[str(conv_id)]["title"] = title


class FakeMessage:
    def __init__(self, client: Store) -> None:
        self.store = client

    def create(self, conversation_id, user_id, role, content, tool_calls=None, metadata=None):
        msg = {
            "id": f"m{next(_ids)}",
            "conversation_id": str(conversation_id),
            "role": role,
            "content": content,
            "tool_calls": tool_calls,
            "metadata": metadata,
            "timestamp": "2026-01-01T00:00:00Z",
        }
        self.store.messages.append(msg)
        return msg

    def get_conversation_history_for_agent(self, conversation_id, user_id, max_messages=20):
        rows = [m for m in self.store.messages if m["conversation_id"] == str(conversation_id)]
        return [{"role": m["role"], "content": m["content"]} for m in rows[-max_messages:]]


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    s = Store()
    monkeypatch.setattr(chat_service, "get_supabase_client_for_user", lambda token: s)
    monkeypatch.setattr(chat_service, "Conversation", FakeConversation)
    monkeypatch.setattr(chat_service, "Message", FakeMessage)
    return s


@pytest.fixture
def agent_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Scripted agent: records its input and streams a tool call, token usage and two tokens."""
    calls: list[dict[str, Any]] = []

    async def fake_stream(user_message, chat_history=None):
        calls.append({"input": user_message, "history": list(chat_history or [])})
        yield {"type": "tool_start", "id": "c1", "tool": "get_trending_terms"}
        yield USAGE
        yield TOOL_END
        yield {"type": "token", "content": "Hello"}
        yield {"type": "token", "content": " there"}
        yield USAGE

    monkeypatch.setattr(chat_service, "stream_agent_async", fake_stream)
    monkeypatch.setattr(chat_service.settings, "llm_provider", "anthropic")
    return calls


def seed_conversation(store: Store) -> str:
    conv = FakeConversation(store).create(USER_ID, title="Earlier chat")
    msgs = FakeMessage(store)
    msgs.create(conv["id"], USER_ID, "user", "earlier question")
    msgs.create(conv["id"], USER_ID, "assistant", "earlier answer")
    return conv["id"]


async def test_stream_passes_prior_turns_without_the_current_message(store, agent_calls):
    conv_id = seed_conversation(store)

    events = [
        e async for e in chat_service.send_message_stream(USER_ID, "  new question ", UUID(conv_id), access_token="tok")
    ]

    assert agent_calls == [
        {
            "input": "new question",
            "history": [
                {"role": "user", "content": "earlier question"},
                {"role": "assistant", "content": "earlier answer"},
            ],
        }
    ]
    assert [e["type"] for e in events] == ["tool_start", "tool_end", "chunk", "chunk", "done"]
    done = events[-1]
    assert done["message"]["content"] == "Hello there"
    assert done["message"]["tool_calls"] == [STORED_CALL]
    assert done["message"]["metadata"]["tools_used"] == ["get_trending_terms"]
    metrics = done["metrics"]
    assert done["message"]["metadata"]["metrics"] == metrics
    assert {k: metrics[k] for k in ("provider", "model", "model_calls", "input_tokens", "output_tokens")} == {
        "provider": "anthropic",
        "model": "claude-opus-5-5",
        "model_calls": 2,
        "input_tokens": 200,
        "output_tokens": 40,
    }
    assert (metrics["tool_calls"], metrics["tool_errors"]) == (1, 0)
    assert 0 <= metrics["time_to_first_token_ms"] <= metrics["latency_ms"]
    assert [m["role"] for m in store.messages] == ["user", "assistant", "user", "assistant"]


async def test_new_conversation_gets_title_and_empty_history(store, agent_calls):
    result = await chat_service.send_message(USER_ID, "What is trending?", None, access_token="tok")

    assert agent_calls[0]["history"] == []
    assert result["conversation_created"] is True
    assert result["message"]["content"] == "Hello there"
    assert result["message"]["tool_calls"] == [STORED_CALL]
    assert result["metrics"]["tool_calls"] == 1
    assert store.conversations[str(result["conversation_id"])]["title"] == "What is trending?"


async def test_other_users_conversation_is_rejected(store, agent_calls):
    conv = FakeConversation(store).create(uuid4())

    with pytest.raises(ValueError, match="not found or access denied"):
        await chat_service.send_message(USER_ID, "hi", UUID(conv["id"]), access_token="tok")
    assert agent_calls == []


async def test_agent_failure_still_saves_a_reply(store, monkeypatch):
    async def broken_stream(user_message, chat_history=None):
        yield {"type": "token", "content": "Partial"}
        raise RuntimeError("provider exploded")

    monkeypatch.setattr(chat_service, "stream_agent_async", broken_stream)

    events = [e async for e in chat_service.send_message_stream(USER_ID, "hi", None, access_token="tok")]

    assert [e["type"] for e in events] == ["chunk", "chunk", "done"]
    assert events[-1]["message"]["content"] == "Something went wrong while answering. Please try again."


async def test_requires_token_and_content(store, agent_calls):
    with pytest.raises(ValueError, match="Access token"):
        await chat_service.send_message(USER_ID, "hi", None, access_token="")
    with pytest.raises(ValueError, match="content is required"):
        await chat_service.send_message(USER_ID, "   ", None, access_token="tok")


def test_agent_history_is_the_most_recent_messages_oldest_first():
    repo = Message(client=object())  # never queried: get_recent_messages is replaced
    newest_first = [{"role": "assistant", "content": f"m{i}"} for i in range(5, 0, -1)]
    repo.get_recent_messages = lambda conversation_id, user_id, count: newest_first[:count]

    history = repo.get_conversation_history_for_agent(uuid4(), uuid4(), max_messages=3)

    assert [h["content"] for h in history] == ["m3", "m4", "m5"]


def test_parse_uuid():
    value = uuid4()
    assert chat_service._parse_uuid(value) is value
    assert chat_service._parse_uuid(str(value)) == value
    assert chat_service._parse_uuid("not-a-uuid") is None
    assert chat_service._parse_uuid(None) is None
