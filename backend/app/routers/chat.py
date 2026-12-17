"""Chat router: send message, list conversations, get messages."""

import json
import logging
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.core.logging import request_id_var
from app.middleware import get_current_user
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
    )


def _sse(event: dict) -> str:
    """One Server-Sent Event carrying the event as JSON."""
    return f"data: {json.dumps(event, default=str)}\n\n"


def _conversation_to_response(conv: dict) -> ConversationResponse:
    """Map DB conversation dict to ConversationResponse."""
    return ConversationResponse(
        id=conv["id"],
        title=conv.get("title"),
        created_at=conv["created_at"],
        updated_at=conv["updated_at"],
    )


@router.post("/message", response_model=SendMessageResponse, status_code=status.HTTP_200_OK)
async def send_message(
    body: SendMessageRequest,
    user: dict = Depends(get_current_user),
):
    """
    Send a message and receive the assistant's reply.

    If `conversation_id` is omitted, a new conversation is created and its title
    is set from the first message. The returned message is the assistant's reply.
    """
    user_id = user["user_id"]
    access_token = user.get("token") or ""
    try:
        result = await chat_service.send_message(
            user_id=user_id,
            content=body.message,
            conversation_id=body.conversation_id,
            access_token=access_token,
        )
    except ValueError as e:
        msg = str(e).lower()
        if "access token is required" in msg:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
            ) from e
        if "not found" in msg or "access denied" in msg:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(e),
            ) from e
        if "content is required" in msg or "cannot be empty" in msg:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e),
            ) from e
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        ) from e

    return SendMessageResponse(
        conversation_id=result["conversation_id"],
        message=_message_to_response(result["message"]),
        conversation_created=result["conversation_created"],
    )


@router.post("/message/stream")
async def send_message_stream(
    body: SendMessageRequest,
    user: dict = Depends(get_current_user),
):
    """
    Stream the assistant reply as Server-Sent Events.

    Events: `chunk` (answer text), `tool_start` / `tool_end` (tool activity, with sources),
    then `done` (the saved message) or `error`. See app.schemas.chat for the shapes.
    """
    user_id = user["user_id"]
    access_token = user.get("token") or ""

    async def event_stream():
        try:
            async for event in chat_service.send_message_stream(
                user_id=user_id,
                content=body.message,
                conversation_id=body.conversation_id,
                access_token=access_token,
            ):
                yield _sse(event)
        except ValueError as e:
            detail = "Not authenticated" if "access token" in str(e).lower() else str(e)
            yield _sse({"type": "error", "detail": detail, "request_id": request_id_var.get()})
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
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    limit: int = 50,
    offset: int = 0,
    user: dict = Depends(get_current_user),
):
    """List the current user's conversations, newest first."""
    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="limit must be between 1 and 100",
        )
    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="offset must be non-negative",
        )
    access_token = user.get("token") or ""
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        conversations = chat_service.list_conversations(
            user_id=user["user_id"],
            limit=limit,
            offset=offset,
            access_token=access_token,
        )
    except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ConnectTimeout) as e:
        logger.warning("Supabase connection error in list_conversations: %s", str(e)[:200])
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection was lost. Please try again.",
        ) from e
    return ConversationListResponse(
        conversations=[_conversation_to_response(c) for c in conversations],
    )


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessageListResponse,
)
async def get_messages(
    conversation_id: UUID,
    limit: int = 100,
    offset: int = 0,
    user: dict = Depends(get_current_user),
):
    """Get messages for a conversation. Returns 404 if not found or not owned by user."""
    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="limit must be between 1 and 200",
        )
    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="offset must be non-negative",
        )
    access_token = user.get("token") or ""
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        conv, messages = chat_service.get_messages(
            conversation_id=conversation_id,
            user_id=user["user_id"],
            limit=limit,
            offset=offset,
            access_token=access_token,
        )
    except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ConnectTimeout) as e:
        logger.warning("Supabase connection error in get_messages: %s", str(e)[:200])
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection was lost. Please try again.",
        ) from e
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied",
        )
    return MessageListResponse(
        messages=[_message_to_response(m) for m in messages],
        conversation_id=conversation_id,
    )
