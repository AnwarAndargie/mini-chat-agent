"""Health check router.

- ``GET /health/live``: liveness. Cheap, no I/O; used by container health checks.
- ``GET /health``: dependency status (Supabase, MCP) and configuration, for diagnostics.
"""

import asyncio
from typing import Any

import httpx
from fastapi import APIRouter

from app.core import settings
from app.services.db import get_db

router = APIRouter()

DEPENDENCY_TIMEOUT_SECONDS = 5.0


async def _query_supabase() -> None:
    """Run a minimal anonymous query to prove the database is reachable (RLS returns no rows)."""
    await get_db().table("conversations").select("id").limit(1).execute()


async def _check_supabase() -> dict[str, Any]:
    try:
        await asyncio.wait_for(_query_supabase(), timeout=DEPENDENCY_TIMEOUT_SECONDS)
    except Exception as e:
        return {"status": "disconnected", "error": str(e) or type(e).__name__}
    return {"status": "connected", "url": settings.supabase_url}


async def _check_mcp() -> dict[str, Any]:
    if not settings.mcp_url:
        return {"status": "disabled"}
    try:
        async with httpx.AsyncClient(timeout=DEPENDENCY_TIMEOUT_SECONDS) as client:
            response = await client.get(f"{settings.mcp_url}/healthz", follow_redirects=True)
    except Exception as e:
        return {"status": "disconnected", "url": settings.mcp_url, "error": str(e) or type(e).__name__}
    if response.status_code != 200:
        return {"status": "unavailable", "url": settings.mcp_url, "status_code": response.status_code}
    return {"status": "connected", "url": settings.mcp_url}


def _configuration() -> dict[str, Any]:
    return {
        "supabase_configured": bool(settings.supabase_url and settings.supabase_key),
        "llm_provider": settings.llm_provider,
        "llm_model": settings.anthropic_model if settings.llm_provider == "anthropic" else settings.gemini_model,
        "llm_configured": settings.llm_configured,
        "tavily_configured": bool(settings.tavily_api_key),
    }


@router.get("/live")
async def liveness() -> dict[str, str]:
    """Report that the process is up and serving requests."""
    return {"status": "ok"}


@router.get("")
async def health_check() -> dict[str, Any]:
    """Report dependency connectivity and configuration.

    Status is ``unhealthy`` when required configuration is missing, ``degraded``
    when a dependency is unreachable, and ``healthy`` otherwise.
    """
    supabase, mcp = await asyncio.gather(_check_supabase(), _check_mcp())
    configuration = _configuration()

    if not (configuration["supabase_configured"] and configuration["llm_configured"]):
        status = "unhealthy"
    elif supabase["status"] != "connected" or mcp["status"] not in ("connected", "disabled"):
        status = "degraded"
    else:
        status = "healthy"

    return {
        "status": status,
        "service": settings.app_name,
        "version": "1.0.0",
        "dependencies": {"supabase": supabase, "mcp": mcp},
        "configuration": configuration,
    }
