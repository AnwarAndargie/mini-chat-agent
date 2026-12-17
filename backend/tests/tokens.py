"""Supabase-style access tokens for tests, signed with a test secret."""

from __future__ import annotations

import time
from uuid import UUID

import jwt

SUPABASE_URL = "https://test-project.supabase.co"
TEST_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
USER_ID = UUID("6f1c1f8e-2d4b-4c7a-9a52-0b6a1f0c9d11")


def make_token(
    *,
    secret: str = TEST_SECRET,
    expires_in: int = 3600,
    audience: str = "authenticated",
    issuer: str = f"{SUPABASE_URL}/auth/v1",
    subject: str = str(USER_ID),
) -> str:
    now = int(time.time())
    claims = {
        "sub": subject,
        "email": "user@example.com",
        "aud": audience,
        "iss": issuer,
        "iat": now,
        "exp": now + expires_in,
        "role": "authenticated",
    }
    return jwt.encode(claims, secret, algorithm="HS256")
