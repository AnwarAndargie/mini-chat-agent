"""Message repository."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from postgrest import AsyncPostgrestClient

TABLE = "messages"
# Joining on the parent conversation scopes every read to the user's own conversations.
_OWNED = "*, conversations!inner(user_id)"


def _without_join(rows: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    for row in rows or []:
        row.pop("conversations", None)
    return rows or []


class Message:
    """Messages in one user's conversations. Pass a client from get_db(access_token) so RLS applies."""

    def __init__(self, client: AsyncPostgrestClient) -> None:
        self.client = client

    async def create(
        self,
        conversation_id: UUID,
        user_id: UUID,
        role: str,
        content: str,
        tool_calls: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        data: dict[str, Any] = {
            "conversation_id": str(conversation_id),
            "user_id": str(user_id),
            "role": role,
            "content": content,
        }
        if tool_calls is not None:
            data["tool_calls"] = tool_calls
        if metadata is not None:
            data["metadata"] = metadata
        result = await self.client.table(TABLE).insert(data).execute()
        return result.data[0] if result.data else None

    async def get_by_conversation_id(
        self, conversation_id: UUID, user_id: UUID, limit: int = 100, offset: int = 0
    ) -> list[dict[str, Any]]:
        """A conversation's messages, oldest first."""
        result = (
            await self.client.table(TABLE)
            .select(_OWNED)
            .eq("conversation_id", str(conversation_id))
            .eq("conversations.user_id", str(user_id))
            .order("timestamp", desc=False)
            .limit(limit)
            .offset(offset)
            .execute()
        )
        return _without_join(result.data)

    async def get_recent_messages(self, conversation_id: UUID, user_id: UUID, count: int = 10) -> list[dict[str, Any]]:
        """A conversation's most recent messages, newest first."""
        result = (
            await self.client.table(TABLE)
            .select(_OWNED)
            .eq("conversation_id", str(conversation_id))
            .eq("conversations.user_id", str(user_id))
            .order("timestamp", desc=True)
            .limit(count)
            .execute()
        )
        return _without_join(result.data)

    async def get_conversation_history_for_agent(
        self, conversation_id: UUID, user_id: UUID, max_messages: int = 20
    ) -> list[dict[str, str]]:
        """
        The newest max_messages messages as {role, content}, oldest first.

        (Reading the oldest N instead would freeze the agent's context once a
        conversation grows past N.)
        """
        recent = await self.get_recent_messages(conversation_id, user_id, count=max_messages)
        return [{"role": m["role"], "content": m["content"]} for m in reversed(recent)]
