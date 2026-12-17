"""Conversation repository."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from postgrest import AsyncPostgrestClient

TABLE = "conversations"


class Conversation:
    """Conversations of one user. Pass a client from get_db(access_token) so RLS applies."""

    def __init__(self, client: AsyncPostgrestClient) -> None:
        self.client = client

    async def create(self, user_id: UUID, title: str | None = None) -> dict[str, Any] | None:
        result = await self.client.table(TABLE).insert({"user_id": str(user_id), "title": title}).execute()
        return result.data[0] if result.data else None

    async def get_by_id(self, conversation_id: UUID, user_id: UUID) -> dict[str, Any] | None:
        result = (
            await self.client.table(TABLE)
            .select("*")
            .eq("id", str(conversation_id))
            .eq("user_id", str(user_id))
            .execute()
        )
        return result.data[0] if result.data else None

    async def get_by_user_id(self, user_id: UUID, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        """The user's conversations, newest first."""
        result = (
            await self.client.table(TABLE)
            .select("*")
            .eq("user_id", str(user_id))
            .order("created_at", desc=True)
            .limit(limit)
            .offset(offset)
            .execute()
        )
        return result.data or []

    async def update(self, conversation_id: UUID, user_id: UUID, title: str | None = None) -> dict[str, Any] | None:
        if title is None:
            return await self.get_by_id(conversation_id, user_id)
        result = (
            await self.client.table(TABLE)
            .update({"title": title})
            .eq("id", str(conversation_id))
            .eq("user_id", str(user_id))
            .execute()
        )
        return result.data[0] if result.data else None

    async def delete(self, conversation_id: UUID, user_id: UUID) -> bool:
        """Delete a conversation; its messages go with it (foreign key cascade)."""
        result = (
            await self.client.table(TABLE).delete().eq("id", str(conversation_id)).eq("user_id", str(user_id)).execute()
        )
        return bool(result.data)
