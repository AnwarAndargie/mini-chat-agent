"""Shared fixtures: a real Anthropic client wired to an in-memory HTTP transport."""

from __future__ import annotations

import anthropic
import httpx2
import pytest

from app.core import settings
from app.services.agent import anthropic_agent
from tests.fakes import FakeAnthropicAPI


@pytest.fixture
def claude_api(monkeypatch: pytest.MonkeyPatch) -> FakeAnthropicAPI:
    api = FakeAnthropicAPI()
    client = anthropic.AsyncAnthropic(
        api_key="test-key",
        max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(api.handler)),
    )
    monkeypatch.setattr(anthropic_agent, "_client", client)
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_model", "claude-opus-5-5")
    monkeypatch.setattr(settings, "anthropic_effort", "medium")
    monkeypatch.setattr(settings, "anthropic_refusal_fallback", True)
    return api
