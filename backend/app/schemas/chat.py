"""Chat request and response schemas.

Non-stream (POST /chat/message) returns:
  {
    "conversation_id": "uuid",
    "message": {
      "id": "uuid",
      "conversation_id": "uuid",
      "role": "assistant",
      "content": "Full reply text.",
      "timestamp": "2026-02-12T12:00:00Z"
    }
  }

Stream (POST /chat/message/stream) returns Server-Sent Events (text/event-stream).
  Each event is a JSON line after "data: ":
  - {"type": "chunk", "content": "..."}  (one or more; append to UI for real-time effect)
  - {"type": "tool_start", "id": "...", "tool": "..."}
  - {"type": "tool_end", "id": "...", "tool": "...", "input": {...}, "is_error": false,
     "sources": [{"title", "url", "publisher"?, "published"?}], "duration_ms": 0}
  - {"type": "done", "conversation_id": "...", "message_id": "...", "message": {...}}
  - {"type": "error", "detail": "..."}   (on failure)
  Frontend: fetch(..., { body: JSON.stringify({message, conversation_id}) }) then read response.body
  with getReader() and parse "data: " lines as JSON.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SendMessageRequest(BaseModel):
    """Request body for sending a chat message."""

    message: str = Field(..., min_length=1, description="User message content")
    conversation_id: UUID | None = Field(
        default=None,
        description="Conversation to reply in; omit to start a new conversation",
    )

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, v: str) -> str:
        return (v or "").strip()

    @field_validator("message")
    @classmethod
    def message_not_empty(cls, v: str) -> str:
        if not v:
            raise ValueError("Message cannot be empty")
        return v


class SourceResponse(BaseModel):
    """A document a tool returned, which the answer can cite."""

    title: str
    url: str
    publisher: str | None = None
    published: str | None = None


class ToolCallResponse(BaseModel):
    """A tool call the agent made while writing a reply."""

    id: str
    tool: str
    input: dict[str, Any] = Field(default_factory=dict)
    is_error: bool = False
    sources: list[SourceResponse] = Field(default_factory=list)
    duration_ms: int | None = None


class MessageResponse(BaseModel):
    """Single message in API responses."""

    id: UUID
    conversation_id: UUID
    role: str = Field(..., description="'user', 'assistant', or 'system'")
    content: str
    timestamp: datetime
    tools_used: list[str] | None = Field(default=None, description="Tools used for this reply (assistant only)")
    tool_calls: list[ToolCallResponse] | None = Field(
        default=None, description="Tool calls behind this reply, with their sources (assistant only)"
    )

    model_config = ConfigDict(from_attributes=True)


class SendMessageResponse(BaseModel):
    """Response after sending a message: the assistant reply and conversation info."""

    conversation_id: UUID
    message: MessageResponse = Field(..., description="The assistant's reply")


class ConversationResponse(BaseModel):
    """Conversation summary for list endpoints."""

    id: UUID
    title: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationListResponse(BaseModel):
    """List of conversations with optional pagination metadata."""

    conversations: list[ConversationResponse]
    total: int | None = Field(default=None, description="Total count when available")


class MessageListResponse(BaseModel):
    """List of messages in a conversation."""

    messages: list[MessageResponse]
    conversation_id: UUID
