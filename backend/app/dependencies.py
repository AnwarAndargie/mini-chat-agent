"""
Request dependencies: the authenticated user and the chat rate limit.

Protected routes declare `user: AuthenticatedUser = Depends(get_current_user)`;
public routes simply don't, so there is no path list to keep in sync.
"""

from __future__ import annotations

import logging
import math

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.auth import AuthenticatedUser, InvalidTokenError, get_token_verifier
from app.core.config import settings
from app.core.rate_limit import SlidingWindowRateLimiter

logger = logging.getLogger(__name__)

# Declared for the OpenAPI "Authorize" button; the header itself is parsed below
# so each failure gets its own message.
bearer_scheme = HTTPBearer(auto_error=False, description="Supabase access token from /auth/login")

_chat_limiter = SlidingWindowRateLimiter(limit=settings.chat_rate_limit_per_minute, window_seconds=60)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    request: Request,
    _credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    authorization = request.headers.get("Authorization")
    if not authorization:
        raise _unauthorized("Missing authorization header")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized("Invalid authorization header format. Expected: Bearer <token>")
    try:
        return await get_token_verifier().verify_async(token.strip())
    except InvalidTokenError as e:
        logger.info("Rejected access token: %s", e)
        raise _unauthorized("Invalid or expired token") from e


def require_configured_llm() -> None:
    """Refuse chat turns up front when the selected LLM provider has no credentials."""
    if not settings.llm_configured:
        logger.warning("chat refused: no credentials for LLM_PROVIDER=%s", settings.llm_provider)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The assistant is not available right now. Please try again later.",
        )


async def enforce_chat_rate_limit(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Limit how many messages one user can send per minute (CHAT_RATE_LIMIT_PER_MINUTE, 0 = off)."""
    retry_after = _chat_limiter.acquire(user.id)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many messages. Please wait a moment and try again.",
            headers={"Retry-After": str(math.ceil(retry_after))},
        )
    return user
