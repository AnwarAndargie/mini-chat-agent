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
