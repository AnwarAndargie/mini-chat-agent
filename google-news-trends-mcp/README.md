# Google News Trends MCP (HTTP)

An MCP server that fetches Google News articles and Google Trends data, hosted over HTTP.

## Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   # exact, locked versions
pip install --no-deps -e .
uvicorn main:app --host 0.0.0.0 --port 8000
```

Dependencies are locked in `requirements.txt`; `pyproject.toml` keeps the compatible ranges (FastMCP stays on 2.x,
because 3.x removed options this server uses). After changing `pyproject.toml`, regenerate the lock in a clean
virtualenv with `pip install . && pip freeze --exclude google-news-trends-mcp > requirements.txt`.

## Tests

```bash
pip install pytest pytest-asyncio
pytest
```

The tests cover the article pipeline (bounded concurrent downloads that keep the feed's order, timeouts, skipped
failures), per-request news windows and trend sorting, and make no network calls.

## Health check

```bash
curl -i http://localhost:8000/healthz
```

## MCP usage example

With the official MCP Python SDK (`mcp>=2`), as the chat backend uses it:

```python
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

transport = streamable_http_client(
    "http://localhost:8000/mcp/",
    http_client=httpx2.AsyncClient(headers={"Authorization": "Bearer <jwt>"}),
)
async with Client(transport) as client:
    tools = await client.list_tools()
    result = await client.call_tool("get_trending_terms", {"geo": "US"})
```

## Environment variables

Create a `.env` file (or set env vars in your deployment). Example in `.env.example`.

## Authorization

Requests to `/mcp` must include an `Authorization: Bearer <jwt>` header. The JWT is verified for:

- Signature: via `MCP_JWT_JWKS_URL` or `MCP_JWT_PUBLIC_KEY`
- Issuer: `MCP_JWT_ISSUER`
- Audience: `MCP_JWT_AUDIENCE` (defaults to `clickup-mcp` if not set)
- Required claims: `exp`, `aud`, `iss`
- Optional scope: `MCP_JWT_REQUIRED_SCOPE` must be present in `scope` or `scp`

If `MCP_JWT_ISSUER` is not set, verification is skipped, for deployments where the server is reachable only on a
private network (as in this repository's Docker Compose setup). If the issuer is set but no signing key source is,
requests return `401`.

## Tools

The following MCP tools are available:

| Tool Name                | Description                                                        |
|--------------------------|--------------------------------------------------------------------|
| **get_news_by_keyword**  | Search for news using specific keywords.                           |
| **get_news_by_location** | Retrieve news relevant to a particular location.                   |
| **get_news_by_topic**    | Get news based on a chosen topic.                                  |
| **get_top_news**         | Fetch the top news stories from Google News.                       |
| **get_trending_terms**   | Return trending keywords from Google Trends for a specified location.|

All of the news related tools have an option to summarize the text of the article using LLM Sampling (if supported) or NLP.

## Docker

```bash
docker build -t google-news-trends-mcp .
docker run --rm -p 8080:8080 google-news-trends-mcp
```

## How the server works (high level)

- `main.py` creates a FastAPI app and mounts the MCP server at `/mcp`.
- `mcp_server.py` builds a `FastMCP` server and registers tools from `tools.py`.
- `AuthorizationMiddleware` validates the JWT before any MCP request is processed.
- `BrowserManager` is started in the MCP lifespan for any browser-based work in tools.

## Auth flow (step by step)

1. Client calls `POST /mcp` with JSON-RPC payload and `Authorization: Bearer <jwt>`.
2. `AuthorizationMiddleware` calls `verify_mcp_jwt(...)`.
3. `verify_mcp_jwt` extracts the bearer token, loads signing key, and validates claims.
4. If valid, the request continues to the MCP tool handler; otherwise a `401` JSON error is returned.
