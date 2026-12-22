"""Access-token verification and the per-user rate limiter."""

from __future__ import annotations

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.auth import InvalidTokenError, SupabaseTokenVerifier
from app.core.rate_limit import SlidingWindowRateLimiter
from tests.tokens import SUPABASE_URL, TEST_SECRET, USER_ID, make_token

EC_KEY = ec.generate_private_key(ec.SECP256R1())


class FakeJwksClient:
    """Serves the test EC public key, as the project's JWKS endpoint would."""

    def get_signing_key_from_jwt(self, token: str):
        if jwt.get_unverified_header(token).get("kid") != "key-1":
            raise jwt.PyJWKClientError("Unable to find a signing key that matches")
        return SimpleNamespace(key=EC_KEY.public_key())


def es256_token(**overrides) -> str:
    now = int(time.time())
    claims = {
        "sub": str(USER_ID),
        "email": "user@example.com",
        "aud": "authenticated",
        "iss": f"{SUPABASE_URL}/auth/v1",
        "exp": now + 3600,
        **overrides,
    }
    return jwt.encode(claims, EC_KEY, algorithm="ES256", headers={"kid": "key-1"})


@pytest.fixture
def verifier() -> SupabaseTokenVerifier:
    return SupabaseTokenVerifier(SUPABASE_URL, TEST_SECRET, jwks_client=FakeJwksClient())


def test_hs256_token_from_this_project_is_accepted(verifier):
    token = make_token()
    user = verifier.verify(token)
    assert (user.id, user.email, user.token) == (USER_ID, "user@example.com", token)


def test_asymmetric_token_is_checked_against_the_jwks(verifier):
    assert verifier.verify(es256_token()).id == USER_ID


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(make_token(audience="anon"), id="wrong audience"),
        pytest.param(make_token(issuer="https://other.supabase.co/auth/v1"), id="other project"),
        pytest.param(make_token(expires_in=-120), id="expired"),
        pytest.param(make_token(secret="not-this-projects-secret-either-way"), id="bad signature"),
        pytest.param(make_token(subject="not-a-uuid"), id="bad subject"),
        pytest.param(es256_token(aud="anon"), id="asymmetric, wrong audience"),
        pytest.param(jwt.encode({"sub": str(USER_ID)}, None, algorithm="none"), id="unsigned"),
        pytest.param("garbage", id="not a jwt"),
    ],
)
def test_invalid_tokens_are_rejected(verifier, token):
    with pytest.raises(InvalidTokenError):
        verifier.verify(token)


def test_unknown_signing_key_is_rejected(verifier):
    token = jwt.encode(
        {"sub": str(USER_ID), "aud": "authenticated", "iss": f"{SUPABASE_URL}/auth/v1", "exp": time.time() + 60},
        EC_KEY,
        algorithm="ES256",
        headers={"kid": "rotated-away"},
    )
    with pytest.raises(InvalidTokenError, match="no signing key"):
        verifier.verify(token)


def test_hs256_needs_the_secret():
    verifier = SupabaseTokenVerifier(SUPABASE_URL, jwt_secret="", jwks_client=FakeJwksClient())
    with pytest.raises(InvalidTokenError, match="SUPABASE_JWT_SECRET"):
        verifier.verify(make_token())


def test_rate_limiter_uses_a_sliding_window_per_key():
    now = [0.0]
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])

    assert limiter.acquire("a") is None
    now[0] = 10
    assert limiter.acquire("a") is None
    assert limiter.acquire("a") == 50  # the first hit leaves the window at t=60
    assert limiter.acquire("b") is None  # other users are unaffected
    now[0] = 60
    assert limiter.acquire("a") is None


def test_rate_limit_of_zero_disables_it():
    limiter = SlidingWindowRateLimiter(limit=0, window_seconds=60)
    assert all(limiter.acquire("a") is None for _ in range(100))
