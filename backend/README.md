# Backend

FastAPI API and a tool-using chat agent that runs on Claude (Anthropic SDK) or Gemini (LangGraph), with Tavily web search and the Google News & Trends MCP server (all five of its tools, over the official MCP client) as tools.

## Run

```bash
pip install -r requirements-dev.txt
cp .env.example .env   # set Supabase, LLM_PROVIDER and its key, optionally Tavily
uvicorn app.main:app --reload
```

## Check

```bash
ruff check . && ruff format --check . && pytest
```

## Main routes

- `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`
- `POST /chat/message`, `POST /chat/message/stream` (SSE)
- `GET /chat/conversations`, `GET /chat/conversations/{conversation_id}/messages`
- `GET /health/live` (liveness), `GET /health` (dependency status)

## Security

- Access tokens are verified locally in `app/core/auth.py`: HS256 with `SUPABASE_JWT_SECRET`, or ES256/RS256
  against the project's JWKS (fetched once, cached for ten minutes). The key is chosen from the token's algorithm
  family, so an HS256 token is never checked against a public key. Expiry, audience (`authenticated`) and issuer
  (`<SUPABASE_URL>/auth/v1`) are required.
- Authentication is a FastAPI dependency (`app/dependencies.py`) on the routes that need it, not a path allowlist.
- Database calls carry the user's token, so Postgres RLS applies; the auth client keeps no session between calls.
- `CHAT_RATE_LIMIT_PER_MINUTE` limits messages per user (in memory, per instance; back it with Redis when scaling
  out).

## Observability

- `X-Request-ID`: accepted from the caller when it is a safe token (letters, digits, `._:-`, up to 128
  characters), generated otherwise; on every log line and in every response, including SSE `error` events.
- `LOG_LEVEL` and `LOG_FORMAT` (`text` or `json`). One access line per request (liveness probes excluded) with
  status and duration; for a stream, the duration covers the whole stream.
- Turn metrics (`app/services/turn_metrics.py`) are built from the agent's events: latency, time to first token,
  model calls, input and output tokens, tool calls and tool errors. They are logged as `turn complete`, stored in
  the assistant message's metadata and returned in the `done` event and the messages API.

## Evals

`evals/` scores the agent on a golden dataset: tool choice, tool arguments, citations that point only at URLs a
tool returned, expected answer content, tool errors and a tool-call budget, plus an optional LLM judge for
grounding. See [evals/README.md](evals/README.md).

```bash
python -m evals.run --category trends     # real agent turns: costs model and API calls
```
