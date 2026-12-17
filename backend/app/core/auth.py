"""
Local verification of Supabase access tokens.

Supabase signs access tokens either with the project's shared JWT secret (HS256)
or, on projects that use asymmetric signing keys, with a key published at
`<project>/auth/v1/.well-known/jwks.json` (ES256 or RS256). Verifying locally
checks the signature, expiry, audience and issuer without a network call per
request (the JWKS is fetched once and cached).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from uuid import UUID

import jwt

from app.core.config import settings

AUDIENCE = "authenticated"
ASYMMETRIC_ALGORITHMS = ("ES256", "RS256")
# Clock skew tolerated between Supabase and this server.
LEEWAY_SECONDS = 30
JWKS_CACHE_SECONDS = 600


class InvalidTokenError(Exception):
    """The token is malformed, expired, or not signed by this project."""


@dataclass(frozen=True)
class AuthenticatedUser:
    id: UUID
    email: str
    # The raw access token, forwarded to Supabase so row-level security sees the user.
    token: str


class SupabaseTokenVerifier:
    def __init__(self, supabase_url: str, jwt_secret: str = "", jwks_client: jwt.PyJWKClient | None = None) -> None:
        base = supabase_url.rstrip("/")
        self.issuer = f"{base}/auth/v1"
        self.jwt_secret = jwt_secret
        self.jwks_client = jwks_client or jwt.PyJWKClient(
            f"{self.issuer}/.well-known/jwks.json", cache_keys=True, lifespan=JWKS_CACHE_SECONDS
        )

    def _key_for(self, token: str, algorithm: str) -> Any:
        # The key is chosen from the algorithm family, so an HS256 token can never
        # be checked against a public key (algorithm confusion).
        if algorithm == "HS256":
            if not self.jwt_secret:
                raise InvalidTokenError("HS256 tokens need SUPABASE_JWT_SECRET")
            return self.jwt_secret
        if algorithm in ASYMMETRIC_ALGORITHMS:
            try:
                return self.jwks_client.get_signing_key_from_jwt(token).key
            except jwt.PyJWKClientError as e:
                raise InvalidTokenError(f"no signing key for token: {e}") from e
        raise InvalidTokenError(f"unsupported algorithm {algorithm!r}")

    def verify(self, token: str) -> AuthenticatedUser:
        """Check the token and return its user (blocking on the first JWKS fetch)."""
        try:
            algorithm = jwt.get_unverified_header(token).get("alg", "")
            claims = jwt.decode(
                token,
                self._key_for(token, algorithm),
                algorithms=[algorithm],
                audience=AUDIENCE,
                issuer=self.issuer,
                leeway=LEEWAY_SECONDS,
                options={"require": ["exp", "sub", "aud", "iss"]},
            )
            return AuthenticatedUser(id=UUID(claims["sub"]), email=claims.get("email") or "", token=token)
        except (jwt.PyJWTError, ValueError) as e:
            raise InvalidTokenError(str(e)) from e

    async def verify_async(self, token: str) -> AuthenticatedUser:
        return await asyncio.to_thread(self.verify, token)


@lru_cache(maxsize=1)
def get_token_verifier() -> SupabaseTokenVerifier:
    if not settings.supabase_url:
        raise RuntimeError("SUPABASE_URL must be set to verify access tokens")
    return SupabaseTokenVerifier(settings.supabase_url, settings.supabase_jwt_secret)
