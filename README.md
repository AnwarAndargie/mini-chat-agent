<div align="center">

# Stringer

**What's trending, why, and where it came from.**

A stringer is a reporter who goes out, gathers the story and files it with sources. This one is an AI agent: ask
what's trending or what's in the news, and it reads live Google Trends, Google News and the web through its
tools, streams a short answer and cites every source.

[![CI](https://github.com/AnwarAndargie/mini-chat-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/AnwarAndargie/mini-chat-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-D97757?style=flat-square&logo=anthropic&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?style=flat-square&logo=googlegemini&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-000000?style=flat-square&logo=anthropic&logoColor=white)
![React](https://img.shields.io/badge/React-149ECA?style=flat-square&logo=react&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?style=flat-square&logo=supabase&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)

![Stringer answering "What's trending in the US right now, and why?" with its research steps, a trends chart, cited sources and run details](docs/demo/stringer-demo.gif)

<table>
  <tr>
    <td width="76%"><img src="docs/screenshots/compare-dark.png" alt="Two countries' trending searches charted side by side, in the dark theme" /></td>
    <td width="24%"><img src="docs/screenshots/phone-answer.png" alt="The same kind of answer on a phone" /></td>
  </tr>
</table>

<sub>Recorded against the bundled mock API (`npm run demo:record`, `npm run demo:screenshots`); the headlines, outlets and numbers shown are sample data.</sub>

</div>

## What it does

You ask *"What's trending in the US right now, and why?"*. Stringer decides which tools it needs, calls them
(several at once when it can) and shows each call as it happens. Trending searches appear as a chart as soon as
they arrive, one per country when you compare. Then it streams an answer whose citations match a numbered list of
sources beside it, along with the model, the latency, the time to first token and the token counts. Questions
that need no live data are answered directly, without tools.

Behind the UI is a FastAPI service running a tool-using agent on **Claude** (Anthropic SDK) or **Gemini**
(LangGraph). Its tools are Tavily web search and a self-hosted **MCP server** for Google News and Trends. Users
and conversations live in Supabase, isolated with Postgres row-level security.

**Read next:** [design notes](docs/design-notes.md), which cover how it is built and the trade-offs, and the
[eval suite](backend/evals/README.md).

## Highlights

- **Two LLM providers, one event protocol.** `LLM_PROVIDER=anthropic` runs a hand-written Claude tool-use loop on
  the official SDK: eager tool-input streaming with schema validation before any tool runs, server-side refusal
  fallback and typed error handling. `gemini` runs a LangGraph model → tools graph. Both emit the same events,
  so the API, the UI and the metrics don't care which one ran.
- **Typed tools with citable sources.** Each tool is a Pydantic input model plus an async function that returns
  text for the model and structured sources for the UI. Bad input goes back to the model as an error it can
  correct.
- **Real MCP integration.** The official MCP Python SDK talks to a vendored FastMCP server over streamable HTTP.
  The backend discovers the server's five news and trends tools at runtime and caches the listing, with a short
  negative cache when the server is down.
- **Evals.** 16 golden cases are scored on tool choice, tool arguments, citations (every link must be a URL a
  tool returned), answer content, tool errors and a tool budget. An optional Claude judge grades grounding. A
  manual CI workflow runs the suite and uploads the reports.
- **Stop means stop.** Closing the stream cancels the agent mid-turn, so nothing more is paid for. The partial
  answer is still saved in a shielded cancel scope, and a test fails without the shield.
- **Production basics.** JWTs are verified locally (HS256 or JWKS; audience, issuer, expiry). Data access is
  async and goes through RLS. Messages are rate limited per user, with `429` and `Retry-After`. Request IDs and
  JSON logs give observability. Containers run as non-root with health checks, and a Render blueprint is
  included.
- **An interface built for evidence.** Citations are chips that preview their source and light it up in the list.
  Tool results render as they land, and finished replies stay mounted, so nothing jumps while you read. Light and
  dark themes, phone layout, keyboard focus and reduced motion are all covered.
- **Tested offline.** 132 backend tests drive the real Anthropic SDK and MCP client against in-memory
  transports, with no network or keys. CI runs ruff, pytest, the MCP server's tests, ESLint, Vitest, the
  TypeScript build and the Docker builds.

## Architecture

```mermaid
flowchart LR
    UI[React UI<br/>research steps · charts · sources] -- "SSE /chat/message/stream" --> API

    subgraph Backend [FastAPI]
        API[Routers] --> MW[JWT verify · rate limit<br/>request id]
        API --> SVC[Chat service<br/>turn metrics]
        SVC --> AG[Agent<br/>Claude loop · Gemini LangGraph]
        AG --> LLM[Claude or Gemini]
        AG --> TV[Tavily tool]
        AG --> MC[MCP client]
    end

    MC -- "streamable HTTP" --> MCP

    subgraph MCP [News & Trends MCP server]
        FM[FastMCP] --> GN[Google News]
        FM --> GT[Google Trends]
    end

    SVC --> SB[(Supabase Postgres<br/>RLS per user)]
    TV --> WEB[(Web)]
```

A turn:

1. The UI posts the message.
2. The API verifies the token and loads the conversation history.
3. The agent streams `tool_start`/`tool_end` and answer chunks.
4. The reply is saved with its tool calls, sources and metrics, then returned in `done`.

## Try it

### UI only, no keys

```bash
cd frontend && npm install
npm run mock-api        # scripted Stringer API on :8000
npm run dev             # http://localhost:5173, any email and password
```

### Full stack

**You need:** Docker, a [Supabase](https://supabase.com) project, a model key (an
[Anthropic API key](https://console.anthropic.com/settings/keys) or a [Gemini key](https://aistudio.google.com/apikey)),
and optionally a [Tavily](https://tavily.com) key.

```bash
git clone https://github.com/AnwarAndargie/mini-chat-agent.git && cd mini-chat-agent
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
cp google-news-trends-mcp/.env.example google-news-trends-mcp/.env
```

1. In `backend/.env`, fill in Supabase, set `LLM_PROVIDER` with the matching key, and optionally add Tavily.
2. Run `backend/app/services/db/supabase/migrations/001_initial_schema.sql` in the Supabase SQL editor.
3. Start the stack:

```bash
docker compose up --build                                              # production-like
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build   # hot reload
```

| Service    | URL                                              |
| ---------- | ------------------------------------------------ |
| UI         | http://localhost:5173                            |
| API docs   | http://localhost:8000/docs                       |
| MCP server | http://localhost:9000/mcp (dev override only)    |

### Deploy

[`render.yaml`](render.yaml) describes the API, the MCP server (a private service) and the static UI as one Render
Blueprint. Its header lists the values to fill in.

## Configuration

Key settings in `backend/.env` ([full list](backend/.env.example)):

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | `anthropic` (Claude) or `gemini` (default) |
| `ANTHROPIC_API_KEY` | Claude access; locally, `ant auth login` also works |
| `ANTHROPIC_MODEL` / `ANTHROPIC_EFFORT` | Default `claude-opus-5-5` at `medium` effort |
| `ANTHROPIC_REFUSAL_FALLBACK` | Retry a safety decline on a fallback model, server-side (default `true`) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Gemini access and model |
| `TAVILY_API_KEY` | Enables web search (the tool is skipped if unset) |
| `MCP_URL` | News & Trends MCP server (`http://host:port`, or a bare `host:port` on a private network) |
| `SUPABASE_URL` / `SUPABASE_KEY` | Auth and database (anon key; RLS does the isolation) |
| `SUPABASE_JWT_SECRET` | Verifies HS256 tokens locally; leave empty for projects on asymmetric keys (JWKS) |
| `CHAT_RATE_LIMIT_PER_MINUTE` | Messages per user per minute (default 20; 0 disables) |
| `AGENT_MAX_ITERATIONS` / `AGENT_TIMEOUT_SECONDS` | Per-turn step and wall-clock limits |
| `LOG_LEVEL` / `LOG_FORMAT` | `text` for development, `json` for production |

When `MCP_JWT_ISSUER` is set, the MCP server verifies a bearer JWT on every request (issuer, audience and either
`MCP_JWT_JWKS_URL` or `MCP_JWT_PUBLIC_KEY`). Leave it unset only when the server is reachable solely from a
private network, as in the compose file and the Render blueprint.

## API

| Method | Route | Description |
| --- | --- | --- |
| `POST` | `/auth/register` · `/auth/login` · `/auth/logout` | Supabase-backed sessions |
| `GET` | `/auth/me` | Current user |
| `POST` | `/chat/message/stream` | Send a message; SSE `start`, `tool_start`, `tool_end`, `chunk`, `done`, `error` |
| `POST` | `/chat/message` | Same, as one JSON response |
| `GET` | `/chat/conversations` | Your conversations |
| `GET` | `/chat/conversations/{id}/messages` | Messages with tool calls, sources and metrics |
| `GET` | `/health/live` · `/health` | Liveness, and dependency status |

## Development

```bash
cd backend  && ruff check . && ruff format --check . && pytest     # API
cd frontend && npm run lint && npm test && npm run build            # UI
cd backend  && python -m evals.run --category trends               # evals (real model calls)
cd frontend && npm run demo:record && npm run demo:screenshots      # README demo and screenshots
```

## Project structure

```
backend/
  app/
    core/              settings, JWT verification, rate limiter, logging
    middleware/        request id and access log
    routers/           auth, chat, health
    services/
      agent/           provider switch, Claude loop, Gemini graph, prompts, typed tools
      tools/           MCP and Tavily clients
      db/              async Supabase repositories, SQL migration
  evals/               golden dataset, scorers, judge, runner
  tests/               pytest suite (SDKs on in-memory transports)
frontend/
  src/                 React UI: SSE client, answers with charts, citations and sources
  scripts/demo/        mock API, demo recorder, screenshots
google-news-trends-mcp/  vendored FastMCP server (news & trends tools)
docs/                    design notes, demo recording, screenshots
render.yaml              deploy blueprint
```

## Credits

[`google-news-trends-mcp`](https://github.com/jmanek/google-news-trends-mcp) by Jesse Manek (MIT), vendored with
changes; see `google-news-trends-mcp/LICENSE`.

## Roadmap

- [ ] OpenTelemetry traces to a collector (request IDs and turn metrics cover debugging today)
- [ ] Redis-backed rate limiting for multi-instance deployments
- [ ] Run the eval suite on a schedule and track scores over time
- [ ] Reuse earlier tool results in follow-up questions
