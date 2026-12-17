"""
Supabase clients.

Every client shares one async HTTP connection pool. Database clients are cheap
per-request wrappers that carry the caller's access token, so row-level security
sees the user; no client keeps a user session between requests.
"""

from __future__ import annotations

import httpx
from postgrest import AsyncPostgrestClient
from supabase_auth import AsyncGoTrueClient

from app.core import settings

REQUEST_TIMEOUT_SECONDS = 15.0

_http_client: httpx.AsyncClient | None = None


def _require_config() -> None:
    if not settings.supabase_url or not settings.supabase_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set")


def get_http_client() -> httpx.AsyncClient:
    """The process-wide connection pool for Supabase requests."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS, follow_redirects=True)
    return _http_client


async def close_http_client() -> None:
    global _http_client
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None


def get_db(access_token: str | None = None) -> AsyncPostgrestClient:
    """
    A PostgREST client acting as the user whose access token is given (anonymous without one).

    Never call aclose() on it: the connection pool is shared.
    """
    _require_config()
    return AsyncPostgrestClient(
        f"{settings.supabase_url.rstrip('/')}/rest/v1",
        headers={
            "apikey": settings.supabase_key,
            "Authorization": f"Bearer {access_token or settings.supabase_key}",
        },
        http_client=get_http_client(),
    )


def get_auth() -> AsyncGoTrueClient:
    """A Supabase Auth client that keeps no session, so concurrent requests never share a user."""
    _require_config()
    return AsyncGoTrueClient(
        url=f"{settings.supabase_url.rstrip('/')}/auth/v1",
        headers={"apikey": settings.supabase_key, "Authorization": f"Bearer {settings.supabase_key}"},
        auto_refresh_token=False,
        persist_session=False,
        http_client=get_http_client(),
    )
