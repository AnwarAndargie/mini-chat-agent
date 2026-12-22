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
  - {"type": "start", "conversation_id": "...", "conversation_created": bool}   (first)
  - {"type": "chunk", "content": "..."}  (one or more; append to UI for real-time effect)
  - {"type": "tool_start", "id": "...", "tool": "..."}
  - {"type": "tool_end", "id": "...", "tool": "...", "input": {...}, "is_error": false,
     "sources": [{"title", "url", "publisher"?, "published"?}],
     "trends": [{"term", "volume"}], "duration_ms": 0}
  - {"type": "done", "conversation_id": "...", "conversation_created": bool, "message_id": "...",
     "message": {...}, "metrics": {...}}   (metrics: see TurnMetricsResponse)
  - {"type": "error", "detail": "...", "request_id": "..."}   (on failure)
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


class TrendResponse(BaseModel):
    """A trending search, with the least number of searches Google reports for it."""

    term: str
    volume: int | None = None


class ToolCallResponse(BaseModel):
    """A tool call the agent made while writing a reply."""

    id: str
    tool: str
    input: dict[str, Any] = Field(default_factory=dict)
    is_error: bool = False
    sources: list[SourceResponse] = Field(default_factory=list)
    trends: list[TrendResponse] = Field(default_factory=list, description="Ranked trending searches, if any")
    duration_ms: int | None = None


class TurnMetricsResponse(BaseModel):
    """How one assistant turn ran: latency, tokens and tool use."""

    provider: str
    model: str | None = None
    latency_ms: int
    time_to_first_token_ms: int | None = None
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    tool_errors: int = 0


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
    metrics: TurnMetricsResponse | None = Field(default=None, description="How the reply ran (assistant only)")
    interrupted: bool = Field(default=False, description="The user stopped this reply before it finished")

    model_config = ConfigDict(from_attributes=True)


class SendMessageResponse(BaseModel):
    """Response after sending a message: the assistant reply and conversation info."""

    conversation_id: UUID
    message: MessageResponse = Field(..., description="The assistant's reply")
    conversation_created: bool = False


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
