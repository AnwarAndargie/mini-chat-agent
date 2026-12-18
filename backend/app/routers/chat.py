"""Chat routes: send a message (plain or streamed), list conversations, read messages."""

import json
import logging
from typing import Any
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.core.auth import AuthenticatedUser
from app.core.logging import request_id_var
from app.dependencies import enforce_chat_rate_limit, get_current_user, require_configured_llm
from app.schemas.chat import (
    ConversationListResponse,
    ConversationResponse,
    MessageListResponse,
    MessageResponse,
    SendMessageRequest,
    SendMessageResponse,
)
from app.services import chat_service

logger = logging.getLogger(__name__)
router = APIRouter()

_DB_CONNECTION_ERRORS = (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ConnectTimeout)


def _message_to_response(msg: dict) -> MessageResponse:
    """Map a stored message to MessageResponse; malformed optional fields are dropped, not fatal."""
    metadata = msg.get("metadata") if isinstance(msg.get("metadata"), dict) else {}
    tools_used = metadata.get("tools_used")
    metrics = metadata.get("metrics")
    tool_calls = msg.get("tool_calls")
    return MessageResponse(
        id=msg["id"],
        conversation_id=msg["conversation_id"],
        role=msg["role"],
        content=msg["content"],
        timestamp=msg["timestamp"],
        tools_used=tools_used if isinstance(tools_used, list) else None,
        tool_calls=tool_calls if isinstance(tool_calls, list) else None,
        metrics=metrics if isinstance(metrics, dict) else None,
        interrupted=metadata.get("interrupted") is True,
    )


def _conversation_to_response(conv: dict) -> ConversationResponse:
    return ConversationResponse(
        id=conv["id"],
        title=conv.get("title"),
        created_at=conv["created_at"],
        updated_at=conv["updated_at"],
    )


def _turn_error(e: ValueError) -> HTTPException:
    """Map the chat service's validation errors to HTTP errors."""
    message = str(e).lower()
    if "access token is required" in message:
        return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if "not found" in message or "access denied" in message:
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    if "content is required" in message:
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


def _database_unavailable(e: Exception) -> HTTPException:
    logger.warning("Supabase connection error: %s", str(e)[:200])
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Database connection was lost. Please try again.",
    )


def _sse(event: dict[str, Any]) -> str:
    """One Server-Sent Event carrying the event as JSON."""
    return f"data: {json.dumps(event, default=str)}\n\n"


@router.post("/message", response_model=SendMessageResponse, dependencies=[Depends(require_configured_llm)])
async def send_message(body: SendMessageRequest, user: AuthenticatedUser = Depends(enforce_chat_rate_limit)):
    """
    Send a message and receive the assistant's reply.

    If `conversation_id` is omitted, a new conversation is created and titled from
    the first message.
    """
    try:
        result = await chat_service.send_message(
            user_id=user.id,
            content=body.message,
            conversation_id=body.conversation_id,
            access_token=user.token,
        )
    except ValueError as e:
        raise _turn_error(e) from e
    return SendMessageResponse(
        conversation_id=result["conversation_id"],
        message=_message_to_response(result["message"]),
        conversation_created=result["conversation_created"],
    )


@router.post("/message/stream", dependencies=[Depends(require_configured_llm)])
async def send_message_stream(body: SendMessageRequest, user: AuthenticatedUser = Depends(enforce_chat_rate_limit)):
    """
    Stream the assistant reply as Server-Sent Events.

    Events: `chunk` (answer text), `tool_start` / `tool_end` (tool activity, with sources),
    then `done` (the saved message and the turn's metrics) or `error`. See app.schemas.chat.
    Closing the connection stops the agent; the partial answer is saved.
    """

    async def event_stream():
        try:
            async for event in chat_service.send_message_stream(
                user_id=user.id,
                content=body.message,
                conversation_id=body.conversation_id,
                access_token=user.token,
            ):
                yield _sse(event)
        except ValueError as e:
            yield _sse({"type": "error", "detail": _turn_error(e).detail, "request_id": request_id_var.get()})
        except Exception:
            # Headers are already sent, so the failure is reported in the stream.
            logger.exception("Chat stream failed")
            yield _sse(
                {
                    "type": "error",
                    "detail": "Something went wrong. Please try again.",
                    "request_id": request_id_var.get(),
                }
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
):
    """The current user's conversations, newest first."""
    try:
        conversations = await chat_service.list_conversations(
            user_id=user.id, limit=limit, offset=offset, access_token=user.token
        )
    except _DB_CONNECTION_ERRORS as e:
        raise _database_unavailable(e) from e
    return ConversationListResponse(conversations=[_conversation_to_response(c) for c in conversations])


@router.get("/conversations/{conversation_id}/messages", response_model=MessageListResponse)
async def get_messages(
    conversation_id: UUID,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
):
    """A conversation's messages, oldest first. 404 if it does not exist or is not the user's."""
    try:
        conv, messages = await chat_service.get_messages(
            conversation_id=conversation_id, user_id=user.id, limit=limit, offset=offset, access_token=user.token
        )
    except _DB_CONNECTION_ERRORS as e:
        raise _database_unavailable(e) from e
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found or access denied")
    return MessageListResponse(messages=[_message_to_response(m) for m in messages], conversation_id=conversation_id)
