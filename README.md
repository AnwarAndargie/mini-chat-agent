<div align="center">

# mini-chat-agent

**A tool-using AI chat agent that streams its answers, searches the live web, and pulls Google Trends through a self-hosted MCP server. It runs on Claude or Gemini, chosen by configuration.**

[![CI](https://github.com/AnwarAndargie/mini-chat-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/AnwarAndargie/mini-chat-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-D97757?style=flat-square&logo=anthropic&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?style=flat-square&logo=googlegemini&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-000000?style=flat-square&logo=anthropic&logoColor=white)
![React](https://img.shields.io/badge/React-149ECA?style=flat-square&logo=react&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?style=flat-square&logo=supabase&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

</div>

---

## What it does

Ask a question and the agent decides whether it needs a tool. It might search the web with Tavily or pull live trending terms from a self-hosted Google News & Trends **MCP server** (vendored in this repo). Then it streams the answer back token by token. Conversations are stored per user in Supabase, with row-level security.

```
You:    What's trending in the UK right now, and why is the top one in the news?
Agent:  ⚙ get_trending_terms(geo="GB")  ⚙ get_news_by_keyword("…")
        Here's what's trending in the UK today… [BBC](https://…) (streams in, with sources)
```

## Highlights

- **Two LLM providers, one switch:** set `LLM_PROVIDER=anthropic` to run the agent on Claude through the official Anthropic SDK, or `gemini` to run it on Gemini as a LangGraph state graph. Both stream the same SSE events, share one typed tool layer and honor the same iteration limit and timeout.
- **Claude agent loop:** a hand-written tool-use loop on the Anthropic SDK with streamed tool input, schema validation before any tool runs, server-side refusal fallback, typed error handling and token usage logging.
- **Gemini on LangGraph:** an explicit model → tools state graph; tool progress is streamed out of the graph with a custom stream writer, and tools in one step run concurrently.
- **Typed tools with citable sources:** each tool is a Pydantic input model plus an async function that returns text for the model and structured sources (title, URL, publisher, date) for the UI. Bad input (for example an unknown country code) goes back to the model as a clear error it can correct, instead of a crash or a silent wrong answer.
- **Real MCP client:** the backend uses the official MCP Python SDK over streamable HTTP, discovers the server's tools at runtime (cached, with a short negative cache when the server is down) and offers all five news and trends tools to the model.
- **Self-hosted MCP server:** `google-news-trends-mcp` is [Jesse Manek's](https://github.com/jmanek/google-news-trends-mcp) open-source FastMCP server (MIT), vendored here and run as its own container. It has five tools (news by keyword, location or topic, top news, trending terms) and Playwright-based article extraction. This repo locks its dependencies, downloads articles concurrently and adds unit tests. This repo adds JWT verification in front of it (JWKS or public key, issuer, audience, scope), which is enforced when `MCP_JWT_ISSUER` is set.
- **Streaming over SSE:** `POST /chat/message/stream` emits `chunk`, `tool_start`, `tool_end` (input, duration, sources, error flag) and `done` events. Tool calls are stored with the assistant message, so sources survive a reload.
- **Observability:** every request gets an `X-Request-ID` (taken from the caller when valid), carried on every log line and returned in the response and in stream errors. Logs are readable text or one JSON object per line (`LOG_FORMAT=json`). Each turn records latency, time to first token, model calls, input/output tokens and tool calls/errors; the metrics are logged, saved with the reply and sent in the `done` event.
- **Graceful degradation:**
  - A tool is registered only when its backend is configured.
  - If the MCP server is down, the agent says so and carries on.
  - With no tools at all, it falls back to a plain chat chain.
- **Auth and data isolation:** Supabase Auth issues JWTs; the API verifies them locally (HS256 with the project secret, or ES256/RS256 against the project's cached JWKS: signature, expiry, audience, issuer), with no auth round trip per request. Every query runs with the user's token, so Postgres RLS policies mean users only ever see their own conversations.
- **Fully async data layer:** Supabase's async PostgREST and Auth clients share one connection pool; no client holds a user session, so concurrent requests can never act as each other.
- **Stop means stop:** closing the stream cancels the agent mid-turn (no more tokens or tool calls are paid for) and the partial answer is saved, marked as interrupted.
- **Per-user rate limit** on sending messages (`CHAT_RATE_LIMIT_PER_MINUTE`), answered with `429` and `Retry-After`.
- **Production-ready containers:** non-root images, a static nginx build of the UI, liveness probes, and a separate dev override with hot reload.
- **Tested and checked in CI:** a pytest suite drives the real Anthropic SDK against a mocked HTTP transport (no network, no API key). GitHub Actions runs ruff, pytest, ESLint, the TypeScript build and the Docker builds on every push.

## Architecture

```mermaid
flowchart LR
    UI[React + Vite<br/>chat UI] -- "SSE /chat/message/stream" --> API

    subgraph Backend [FastAPI backend]
        API[Routers<br/>auth · chat · health] --> MW[JWT verification<br/>+ rate limit]
        API --> SVC[Chat service]
        SVC --> AG[Agent<br/>Claude: Anthropic SDK loop<br/>Gemini: LangGraph]
        AG --> LLM[Claude or Gemini]
        AG --> TV[Tavily tool]
        AG --> MC[MCP client<br/>5 news & trends tools]
    end

    MC -- "streamable HTTP + Bearer JWT" --> MCP

    subgraph MCP [google-news-trends-mcp]
        FM[FastMCP server] --> GN[Google News]
        FM --> GT[Google Trends]
        FM --> PW[Playwright<br/>article fetch]
    end

    SVC --> SB[(Supabase Postgres<br/>conversations · messages<br/>RLS per user)]
    TV --> WEB[(Web)]
```

**A single request:**
1. The UI posts the message.
2. The chat service creates or loads the conversation, reads the recent history, and saves the user turn.
3. The agent runs with that history and the new message. Tool calls are streamed as `tool_start` and `tool_end` events, and answer tokens as `chunk` events.
4. The final assistant message is saved with its tool calls and sources, and returned in the `done` event.

## Tech stack

| Part        | Stack                                                                  |
| ----------- | ---------------------------------------------------------------------- |
| Agent       | Claude via the Anthropic Python SDK, or Gemini via LangGraph           |
| Tools       | Tavily search, MCP server (FastMCP) via the official MCP Python SDK    |
| Backend     | FastAPI, Pydantic v2 + Pydantic Settings, SSE, httpx                   |
| Data & auth | Supabase Auth + Postgres with RLS                                      |
| Frontend    | React 18, Vite, TypeScript, Tailwind CSS v4, shadcn/ui, React Router 7 |
| Quality     | pytest, ruff, ESLint, `tsc -b`, GitHub Actions, Dependabot             |
| Ops         | Docker (multi-stage, non-root), Docker Compose, nginx                  |

## Quick start

**You need:** Docker, a [Supabase](https://supabase.com) project, a model key (an [Anthropic API key](https://console.anthropic.com/settings/keys) or a [Gemini API key](https://aistudio.google.com/apikey)), and optionally a [Tavily](https://tavily.com) key.

```bash
git clone https://github.com/AnwarAndargie/mini-chat-agent.git
cd mini-chat-agent

cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
cp google-news-trends-mcp/.env.example google-news-trends-mcp/.env
```

1. In `backend/.env`, fill in Supabase, set `LLM_PROVIDER` (`anthropic` or `gemini`) with the matching key, and optionally add Tavily.
2. Run `backend/app/services/db/supabase/migrations/001_initial_schema.sql` in the Supabase SQL editor.
3. Start everything:

```bash
# production-like: built images, static UI served by nginx
docker compose up --build

# development: hot reload for the backend and the Vite dev server
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

| Service    | URL                                                    |
| ---------- | ------------------------------------------------------ |
| Chat UI    | http://localhost:5173                                  |
| API docs   | http://localhost:8000/docs (Swagger, with Bearer auth) |
| MCP server | http://localhost:9000/mcp (dev override only)          |

The UI's API URL is baked in at build time from `VITE_API_URL` in the root `.env`.

### Run without Docker

```bash
# backend
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload

# frontend
cd frontend && npm install && npm run dev
```

## Configuration

Key settings in `backend/.env`:

| Variable                  | Purpose                                                   |
| ------------------------- | --------------------------------------------------------- |
| `LLM_PROVIDER`            | `anthropic` (Claude) or `gemini` (default)                |
| `ANTHROPIC_API_KEY`       | Claude access (locally, `ant auth login` also works)      |
| `ANTHROPIC_MODEL`         | Defaults to `claude-opus-5-5`                             |
| `ANTHROPIC_EFFORT`        | `low` to `max`: reasoning depth vs. cost (default `medium`) |
| `ANTHROPIC_REFUSAL_FALLBACK` | Retry a safety decline on a fallback model, server-side (default `true`) |
| `GEMINI_API_KEY`          | Gemini access                                             |
| `GEMINI_MODEL`            | Defaults to a tool-safe Flash model                       |
| `TAVILY_API_KEY`          | Enables web search (the tool is skipped if unset)         |
| `MCP_URL` / `MCP_TIMEOUT` | Where the news and trends MCP server lives                |
| `MCP_AUTH_HEADER`         | Bearer token sent to the MCP server                       |
| `AGENT_MAX_ITERATIONS`    | Maximum agent steps per turn (default 10)                 |
| `AGENT_TIMEOUT_SECONDS`   | Wall-clock limit per turn (default 60)                    |
| `SUPABASE_*`              | Auth and database                                         |

When `MCP_JWT_ISSUER` is set, the MCP server checks every request against it, `MCP_JWT_AUDIENCE`, and either `MCP_JWT_JWKS_URL` or `MCP_JWT_PUBLIC_KEY`. When it is unset, verification is skipped. That is only safe when the server is reachable from a private network alone, as in the default compose file.

## API

| Method | Route                       | Description                                |
| ------ | --------------------------- | ------------------------------------------ |
| `POST` | `/auth/register` · `/auth/login` | Get a Supabase-issued JWT             |
| `POST` | `/auth/logout` · `GET /auth/me`  | Session management                    |
| `POST` | `/chat/message`             | Send a message, get the full reply         |
| `POST` | `/chat/message/stream`      | Same, streamed as Server-Sent Events       |
| `GET`  | `/chat/conversations`       | List your conversations                    |
| `GET`  | `/chat/conversations/{conversation_id}/messages` | Message history       |
| `GET`  | `/health/live`              | Liveness probe (no dependency calls)       |
| `GET`  | `/health`                   | Dependency and configuration status        |

## Development

```bash
# backend: lint, format check, tests
cd backend
ruff check . && ruff format --check . && pytest

# frontend: lint, type-check and build
cd frontend
npm run lint && npm run build
```

The same checks run in CI (`.github/workflows/ci.yml`), along with the Docker image builds.

## Project structure

```
backend/
  app/
    routers/          auth, chat, health
    middleware/       JWT auth
    services/
      agent/          provider switch, Claude loop, Gemini agent, typed tool registry
      tools/          Tavily + MCP clients
      db/             Supabase repositories and SQL migration
  tests/              pytest suite (Anthropic SDK on a mocked transport)
frontend/
  src/                React chat UI, SSE client, auth context
google-news-trends-mcp/
  mcp_server.py       FastMCP server and tool registration
  tools.py            news and trends tools, Playwright fetcher
  security/           JWT verification
docker-compose.yml        production-like stack
docker-compose.dev.yml    hot-reload override
.github/                  CI workflow, Dependabot
```

## Credits

- [`google-news-trends-mcp`](https://github.com/jmanek/google-news-trends-mcp) by Jesse Manek (MIT). See `google-news-trends-mcp/LICENSE`.

## Roadmap

- [ ] Eval suite: a golden question set that scores tool choice and answer grounding, run in CI
- [ ] Tracing with Langfuse or LangSmith: per-turn latency, tokens and cost
- [ ] Move the agent to LangGraph for explicit state and retries
- [ ] Cite sources inline in streamed answers
- [ ] Public demo deployment
