"""
Chat service: orchestrates conversations, messages, and the agent.

Provides a single place for send-message and history logic so the router stays thin
and logic is reusable and testable.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, TypeVar
from uuid import UUID

import httpx

from app.core import settings
from app.services.agent import stream_agent_async
from app.services.db import Conversation, Message
from app.services.db.supabase_client import get_supabase_client_for_user
from app.services.turn_metrics import TurnMetrics

logger = logging.getLogger(__name__)

T = TypeVar("T")


# Connection errors that may be transient (Supabase/PostgREST "Server disconnected").
def _is_connection_error(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ConnectTimeout)):
        return True
    try:
        import httpcore

        if isinstance(exc, httpcore.RemoteProtocolError):
            return True
    except ImportError:
        pass
    if exc.__class__.__name__ == "RemoteProtocolError" and "httpcore" in (exc.__class__.__module__ or ""):
        return True
    if isinstance(exc, OSError) and "disconnected" in str(exc).lower():
        return True
    return False


def _with_retry_on_disconnect(fn: Callable[[], T], max_attempts: int = 2) -> T:
    """Run fn(); on connection/disconnect errors, retry once after a short delay."""
    last: BaseException | None = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as e:
            last = e
            if _is_connection_error(e) and attempt < max_attempts - 1:
                logger.warning("Supabase connection error (attempt %s), retrying: %s", attempt + 1, str(e)[:200])
                time.sleep(0.3)
                continue
            raise
    assert last is not None
    raise last


# Default number of recent messages to pass to the agent for context
DEFAULT_AGENT_HISTORY_LIMIT = 20
_STREAM_FAILED = "Something went wrong while answering. Please try again."


def _parse_uuid(value: Any) -> UUID | None:
    """Parse a string or UUID to UUID; return None if invalid."""
    if value is None:
        return None
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, TypeError):
        return None


def _tool_call_record(event: dict[str, Any]) -> dict[str, Any]:
    """A finished tool call as stored in messages.tool_calls (the tool_end event without its type)."""
    return {k: v for k, v in event.items() if k != "type"}


def _assistant_metadata(tool_calls: list[dict[str, Any]], metrics: dict[str, Any]) -> dict[str, Any]:
    metadata: dict[str, Any] = {"metrics": metrics}
    tools_used = list(dict.fromkeys(call["tool"] for call in tool_calls))
    if tools_used:
        metadata["tools_used"] = tools_used
    return metadata


def _conversation_title(first_message: str) -> str:
    return first_message[:200] + ("..." if len(first_message) > 200 else "")


@dataclass
class _Turn:
    """One user turn: where it is stored and what the agent is given."""

    conversations: Conversation
    messages: Message
    user_id: UUID
    conversation_id: UUID
    conversation_created: bool
    content: str
    history: list[dict[str, Any]]


def _start_turn(user_id: Any, content: str, conversation_id: UUID | None, access_token: str | None) -> _Turn:
    """
    Validate the request, find or create the conversation, load the agent's history
    and save the user's message.

    Raises:
        ValueError: missing token or content, or a conversation that is not the user's.
    """
    if not access_token:
        raise ValueError("Access token is required for RLS")
    user_id = _parse_uuid(user_id) or user_id
    content = (content or "").strip()
    if not content:
        raise ValueError("Message content is required")

    client = get_supabase_client_for_user(access_token)
    conv_repo = Conversation(client=client)
    msg_repo = Message(client=client)

    if conversation_id is not None:
        conv = conv_repo.get_by_id(conversation_id, user_id)
        if not conv:
            raise ValueError("Conversation not found or access denied")
        conv_id, created = UUID(conv["id"]), False
    else:
        new_conv = conv_repo.create(user_id, title=None)
        if not new_conv:
            raise ValueError("Failed to create conversation")
        conv_id, created = UUID(new_conv["id"]), True

    # Prior turns, loaded before this message is saved so the current question
    # reaches the agent once (as its input), not twice.
    history = (
        []
        if created
        else msg_repo.get_conversation_history_for_agent(
            conversation_id=conv_id, user_id=user_id, max_messages=DEFAULT_AGENT_HISTORY_LIMIT
        )
    )

    if not msg_repo.create(conversation_id=conv_id, user_id=user_id, role="user", content=content):
        raise ValueError("Failed to save user message")
    return _Turn(conv_repo, msg_repo, user_id, conv_id, created, content, history)


def _save_reply(
    turn: _Turn, text: str, tool_calls: list[dict[str, Any]], metrics: dict[str, Any]
) -> dict[str, Any] | None:
    """Save the assistant's reply (and title a new conversation); None if the reply could not be saved."""
    message = turn.messages.create(
        conversation_id=turn.conversation_id,
        user_id=turn.user_id,
        role="assistant",
        content=text or "(No response)",
        tool_calls=tool_calls or None,
        metadata=_assistant_metadata(tool_calls, metrics),
    )
    if not message:
        logger.error("Failed to save assistant message for conversation %s", turn.conversation_id)
    if turn.conversation_created:
        turn.conversations.update(turn.conversation_id, turn.user_id, title=_conversation_title(turn.content))
    return message


async def send_message_stream(
    user_id: UUID,
    content: str,
    conversation_id: UUID | None = None,
    access_token: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """
    Run one user turn, streaming the reply.

    Yields `chunk` (answer text), `tool_start` and `tool_end` events as the agent
    produces them, then one `done` event with the saved message and the turn's
    metrics. Uses access_token so RLS sees the user.

    Raises:
        ValueError: before anything is yielded, for a missing token or content, or a
            conversation that is not the user's.
    """
    turn = _start_turn(user_id, content, conversation_id, access_token)
    metrics = TurnMetrics(provider=settings.llm_provider)
    parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []

    try:
        async for event in stream_agent_async(turn.content, turn.history):
            metrics.observe(event)
            kind = event["type"]
            if kind == "token" and event["content"]:
                parts.append(event["content"])
                yield {"type": "chunk", "content": event["content"]}
            elif kind == "tool_start":
                yield event
            elif kind == "tool_end":
                tool_calls.append(_tool_call_record(event))
                yield event
    except Exception:
        logger.exception("Agent stream failed")
        parts = [_STREAM_FAILED]
        yield {"type": "chunk", "content": _STREAM_FAILED}

    summary = metrics.summary()
    logger.info("turn complete", extra={"conversation_id": str(turn.conversation_id), **summary})
    message = _save_reply(turn, "".join(parts).strip(), tool_calls, summary)
    yield {
        "type": "done",
        "conversation_id": str(turn.conversation_id),
        "conversation_created": turn.conversation_created,
        "message_id": str(message["id"]) if message else None,
        "message": message,
        "metrics": summary,
    }


async def send_message(
    user_id: UUID,
    content: str,
    conversation_id: UUID | None = None,
    access_token: str | None = None,
) -> dict[str, Any]:
    """
    Run one user turn and return the saved reply (the non-streaming form of send_message_stream).

    Returns:
        {"conversation_id": UUID, "message": saved assistant message,
         "conversation_created": bool, "metrics": turn metrics}

    Raises:
        ValueError: as send_message_stream, or if the reply could not be saved.
    """
    done: dict[str, Any] = {}
    async for event in send_message_stream(user_id, content, conversation_id, access_token):
        if event["type"] == "done":
            done = event
    if not done.get("message"):
        raise ValueError("Failed to save assistant reply")
    return {
        "conversation_id": UUID(done["conversation_id"]),
        "message": done["message"],
        "conversation_created": done["conversation_created"],
        "metrics": done["metrics"],
    }


def list_conversations(
    user_id: UUID,
    limit: int = 50,
    offset: int = 0,
    access_token: str | None = None,
) -> list[dict[str, Any]]:
    """
    List conversations for a user, newest first. Uses access_token for RLS.

    Args:
        user_id: Authenticated user's UUID.
        limit: Max number of conversations to return.
        offset: Number to skip (for pagination).
        access_token: Supabase access token (required so RLS sees auth.uid()).

    Returns:
        List of conversation dicts (id, title, created_at, updated_at, etc.).
    """
    if not access_token:
        raise ValueError("Access token is required for RLS")
    user_id = _parse_uuid(user_id) or user_id
    client = get_supabase_client_for_user(access_token)

    def _fetch() -> list[dict[str, Any]]:
        return Conversation(client=client).get_by_user_id(user_id, limit=limit, offset=offset)

    return _with_retry_on_disconnect(_fetch)


def get_messages(
    conversation_id: UUID,
    user_id: UUID,
    limit: int = 100,
    offset: int = 0,
    access_token: str | None = None,
) -> tuple[dict | None, list[dict[str, Any]]]:
    """
    Get messages for a conversation. Ensures the conversation belongs to the user. Uses access_token for RLS.

    Args:
        conversation_id: Conversation UUID.
        user_id: Authenticated user's UUID.
        limit: Max messages to return.
        offset: Number to skip (for pagination).
        access_token: Supabase access token (required so RLS sees auth.uid()).

    Returns:
        (conversation_dict_or_None, list_of_messages).
        If the conversation is not found or not owned by user, first element is None
        and the list is empty.
    """
    if not access_token:
        raise ValueError("Access token is required for RLS")
    user_id = _parse_uuid(user_id) or user_id
    conv_id = _parse_uuid(conversation_id) or conversation_id
    client = get_supabase_client_for_user(access_token)
    conv_repo = Conversation(client=client)
    msg_repo = Message(client=client)

    def _fetch_conv() -> dict | None:
        return conv_repo.get_by_id(conv_id, user_id)

    conv = _with_retry_on_disconnect(_fetch_conv)
    if not conv:
        return None, []

    def _fetch_messages() -> list[dict[str, Any]]:
        return msg_repo.get_by_conversation_id(
            conversation_id=conv_id,
            user_id=user_id,
            limit=limit,
            offset=offset,
        )

    messages = _with_retry_on_disconnect(_fetch_messages)
    return conv, messages
