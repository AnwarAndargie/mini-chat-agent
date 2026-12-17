"""
Client for the Google News & Trends MCP server, on the official `mcp` SDK.

Each operation opens a short-lived MCP session (Streamable HTTP), so there is no
connection state to repair when the server restarts. Tool discovery is cached:
a successful listing for `ttl` seconds, a failed one briefly, so an MCP outage
costs one failed probe per window instead of one per chat turn.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool

from app.core import settings

logger = logging.getLogger(__name__)

CLIENT_NAME = "mini-chat-agent"
_FAILED_DISCOVERY_TTL_SECONDS = 30.0


class McpToolError(RuntimeError):
    """The MCP server could not be reached, or it rejected a tool call."""


ClientFactory = Callable[[], Client]


@dataclass
class _Listing:
    tools: dict[str, Tool]
    expires_at: float


class McpConnection:
    """One MCP server: tool discovery and tool calls."""

    def __init__(self, client_factory: ClientFactory, *, discovery_ttl: float = 300.0) -> None:
        self._client_factory = client_factory
        self._discovery_ttl = discovery_ttl
        self._listing: _Listing | None = None

    async def list_tools(self) -> dict[str, Tool]:
        """Tools the server advertises, by name. Empty when the server is unreachable."""
        now = time.monotonic()
        if self._listing and self._listing.expires_at > now:
            return self._listing.tools
        try:
            async with self._client_factory() as client:
                result = await client.list_tools()
            tools = {tool.name: tool for tool in result.tools}
            self._listing = _Listing(tools, now + self._discovery_ttl)
        except Exception as e:  # noqa: BLE001 - discovery failure means "no MCP tools", not a crash
            logger.warning("MCP tool discovery failed: %s", str(e)[:200])
            self._listing = _Listing({}, now + _FAILED_DISCOVERY_TTL_SECONDS)
        return self._listing.tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Call a tool and return its decoded result (structured content when available)."""
        try:
            async with self._client_factory() as client:
                result = await client.call_tool(name, arguments)
        except Exception as e:
            raise McpToolError(f"MCP call to {name} failed: {type(e).__name__}") from e
        if result.is_error:
            raise McpToolError(f"{name} returned an error: {text_of(result)[:200]}")
        return decode_result(result)

    def invalidate(self) -> None:
        """Forget the cached tool listing (e.g. after the server was redeployed)."""
        self._listing = None


def text_of(result: CallToolResult) -> str:
    return "\n".join(getattr(block, "text", "") for block in result.content if getattr(block, "text", None))


def decode_result(result: CallToolResult) -> Any:
    """
    The tool's return value as plain JSON data.

    Servers wrap non-object return values as {"result": ...} in structured content;
    older servers send only text blocks, one JSON document per block or per item.
    """
    structured = result.structured_content
    if structured is not None:
        if isinstance(structured, dict) and set(structured) == {"result"}:
            return structured["result"]
        return structured

    decoded: list[Any] = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text is None:
            continue
        try:
            decoded.append(json.loads(text))
        except json.JSONDecodeError:
            decoded.append(text)
    if len(decoded) == 1:
        return decoded[0]
    return decoded


def _http_client_factory(url: str, auth_header: str, timeout: float) -> ClientFactory:
    headers: dict[str, str] = {}
    token = auth_header.strip()
    if token:
        headers["Authorization"] = token if token.lower().startswith("bearer ") else f"Bearer {token}"

    def factory() -> Client:
        http_client = httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(timeout))
        return Client(
            streamable_http_client(url, http_client=http_client),
            read_timeout_seconds=timeout,
        )

    return factory


def mcp_endpoint(base_url: str) -> str:
    """
    The MCP endpoint for a server base URL. A bare host:port (as hosting platforms
    give for private services) is taken as plain HTTP on a private network.
    """
    base = base_url.strip().rstrip("/")
    if not base:
        return ""
    if "://" not in base:
        base = f"http://{base}"
    return f"{base}/mcp/"


_connection: McpConnection | None = None


def get_mcp_connection() -> McpConnection | None:
    """Shared connection to the configured MCP server, or None when MCP_URL is unset."""
    global _connection
    url = mcp_endpoint(settings.mcp_url or "")
    if not url:
        return None
    if _connection is None:
        _connection = McpConnection(
            _http_client_factory(url, settings.mcp_auth_header or "", float(settings.mcp_timeout)),
        )
    return _connection
