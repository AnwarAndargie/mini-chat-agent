"""
Account operations against Supabase Auth: sign up, sign in, sign out.

Each call uses a session-less auth client, so no user's session is ever stored
on a client that another request could reuse.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import UUID

from app.services.db import get_auth

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """A sign-up or sign-in the user can fix (bad credentials, existing account, ...)."""


class AuthRateLimitError(Exception):
    """Supabase Auth's own rate limit was hit."""


@dataclass(frozen=True)
class Session:
    user_id: UUID
    email: str
    access_token: str
    expires_at: float | None


def _is_rate_limit(message: str) -> bool:
    return "rate limit" in message or "rate_limit" in message


async def sign_up(email: str, password: str) -> Session | None:
    """
    Register a user. Returns their session, or None when Supabase sent a
    confirmation email instead (email confirmation enabled).
    """
    try:
        response = await get_auth().sign_up({"email": email, "password": password})
    except Exception as e:
        message = str(e).lower()
        if _is_rate_limit(message):
            raise AuthRateLimitError("Too many sign-up attempts. Please try again in an hour.") from e
        if "already registered" in message or "already exists" in message:
            raise AuthError("An account with this email already exists. Please sign in.") from e
        logger.warning("Sign-up failed: %s", e)
        raise AuthError("Could not create the account. Please try again.") from e

    if not response.user:
        raise AuthError("Could not create the account. Please try again.")
    if response.session:
        return Session(
            UUID(response.user.id),
            response.user.email or email,
            response.session.access_token,
            response.session.expires_at,
        )
    # No session: a new user awaiting confirmation has identities; an existing email has none.
    if response.user.identities:
        return None
    raise AuthError("An account with this email already exists. Please sign in.")


async def sign_in(email: str, password: str) -> Session:
    try:
        response = await get_auth().sign_in_with_password({"email": email, "password": password})
    except Exception as e:
        message = str(e).lower()
        if _is_rate_limit(message):
            raise AuthRateLimitError("Too many login attempts. Please try again in an hour.") from e
        if "email not confirmed" in message:
            raise AuthError("Email not confirmed. Please check your inbox and click the confirmation link.") from e
        if "invalid login credentials" in message:
            raise AuthError("Invalid email or password") from e
        logger.warning("Sign-in failed: %s", e)
        raise AuthError("Could not sign in. Please try again.") from e

    if not (response.user and response.session):
        raise AuthError("Invalid email or password")
    return Session(
        UUID(response.user.id),
        response.user.email or email,
        response.session.access_token,
        response.session.expires_at,
    )


async def sign_out(access_token: str) -> None:
    """End the session behind access_token on every device. Failures are logged, not raised."""
    try:
        await get_auth().admin.sign_out(access_token)
    except Exception as e:
        logger.warning("Sign-out failed: %s", e)
