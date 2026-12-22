# Stringer: design notes

Stringer answers questions about what is happening right now, such as trending searches, the news and recent
events, and cites where each claim came from. This document explains how it is built and why, and what was
traded off along the way.

## The problem

A language model alone cannot answer "what's trending in Japan, and why?": its knowledge stops at its training
cutoff, and when it guesses, it guesses confidently. A useful answer needs three things the model doesn't have:

1. **Live data**: trending searches, current headlines, the open web.
2. **Provenance**: the reader should be able to check every claim.
3. **Honest failure**: when a data source is down, say so rather than invent.

Stringer is a tool-using agent built around those three needs. The rest of the system (auth, storage,
streaming and ops) exists so that it can run as a multi-user product rather than a notebook.

## Shape of a turn

```
browser ── POST /chat/message/stream ──▶ FastAPI
                                          │ verify JWT locally · rate limit · request id
                                          ▼
                                     chat service ── load history / save turn ──▶ Supabase (RLS)
                                          │
                                          ▼
                                       agent (Claude loop | Gemini LangGraph)
                                          │ tool calls, concurrently within a step
                     ┌────────────────────┼─────────────────────┐
                     ▼                    ▼                     ▼
              get_trending_terms    get_news_by_*         tavily_web_search
                     └──── MCP client ────┘                     │
                          (streamable HTTP)                     │
                                ▼                               ▼
                    news & trends MCP server               Tavily API
```

The agent emits a small, provider-neutral event protocol: `token`, `tool_start`, `tool_end` and `usage`. The
chat service turns those into the client's SSE stream (`start`, `chunk`, `tool_start`, `tool_end`, `done`),
gathers turn metrics from the same events and saves the reply. Nothing downstream of the agent knows which
model produced the events.

## Decisions

### Two providers behind one event protocol

The agent runs on Claude (the official Anthropic SDK) or Gemini (LangChain's chat model on a LangGraph state
graph), chosen with `LLM_PROVIDER`. Supporting both was a requirement. A thin adapter layer over a common
framework abstraction would also have worked, but it would hide the parts that differ most between providers:
streaming tool input, thinking blocks and refusals. So each provider gets its own loop, written against its own
SDK, and they meet at the event protocol:

- **Claude**: a hand-written tool-use loop. Tool input streams eagerly and is validated against the tool's
  Pydantic model before anything runs; malformed input goes back to the model as an error it can correct. The
  turn's message list is only ever appended to, so thinking blocks stay valid across tool calls. Refusals are
  handled as a stop reason, with the server-side refusal fallback on by default.
- **Gemini**: an explicit model → tools graph. Tool progress leaves the graph through a custom stream writer,
  so the UI sees the same `tool_start`/`tool_end` events.

Both share the tool registry, the system prompt, the iteration limit and the wall-clock timeout, and both
are tested offline: the Claude loop against the real SDK on a mocked HTTP transport, the Gemini graph with a
scripted chat model.

### Tools are declared once and carry their sources

A tool is a name, a description, a Pydantic input model and an async function returning a `ToolOutput`: text
for the model plus structured `Source`s (title, URL, publisher, date) for the UI. Both providers build their
tool schemas from these declarations, so the providers cannot drift apart.

Sources travel separately from the text the model reads. The UI lists them beside the answer and ties each
inline citation to its entry. They are stored with the reply so they survive a reload, and the evals use them to
check citations (see below). Trending searches travel the same way, as ranked terms with volumes, which is what
the UI charts.

A tool is only offered when its backend is configured, and the MCP tools only when the server advertises them.
The model never sees a tool that will certainly fail. If the MCP server goes down mid-session, the call
returns an error the model reports instead of crashing the turn.

### A real MCP client, not a hand-rolled HTTP call

The news and trends tools live in a separate MCP server (an open-source FastMCP server, vendored and hardened
here: dependencies locked, article downloads concurrent with a timeout, a sorting crash fixed, unit tests
added). The backend talks to it with the official MCP Python SDK over streamable HTTP. It discovers the tools at
runtime, caches the listing, and keeps a short negative cache, so a dead server costs one timeout rather than
one per request. Keeping the server separate means the scraping-heavy dependency tree (Playwright, newspaper)
never enters the API image.

### Citations you can check, and checks you can run

The system prompt asks for inline markdown links using only URLs the tools returned. A prompt alone does not
guarantee that, so the eval suite checks it:

- A deterministic `citations` scorer compares every link in an answer with the URLs the tools returned in that
  turn. An invented URL fails the case. It needs no model call, so it can run on every change.
- An optional grounding judge (Claude, structured output) reads the tool outputs and the answer, and flags
  claims the outputs don't support. This covers what string matching can't: whether the sentence around a
  link says what the source says.

The golden dataset tests behaviour, not headlines, because the news changes daily: which tool was chosen,
with which arguments, whether a no-tool question stayed tool-free, whether a follow-up used the conversation
history. Checks that cannot apply (a tool that wasn't configured) are skipped rather than failed, so a run
without a Tavily key still produces a meaningful score.

### Stop means stop, and the partial answer is kept

Pressing Stop closes the SSE connection. Starlette cancels the request task, and cancellation propagates into
the agent, so no further tokens or tool calls are paid for. The awkward part is saving what was already
written: the request is being cancelled, so a plain `await` in the cleanup is cancelled too. The save runs in
a shielded cancel scope, and a test proves the shield matters by failing without it. The UI keeps the partial
answer, marks it "Stopped", and shows it again after a reload, because it was really saved.

### Auth without a round trip

Supabase issues the JWTs, and the API verifies them locally: HS256 with the project secret, or ES256/RS256
against the project's JWKS, cached. Expiry, audience and issuer are required, and the key is chosen by the
token's algorithm family, so an HS256 token is never checked against a public key. Every database call carries
the user's token, so Postgres row-level security, not application code, keeps users' conversations apart. The
Supabase clients share one connection pool but hold no session, so concurrent requests cannot act as each
other.

### Observable by default

Every request gets an `X-Request-ID` (accepted from the caller when safe), which appears on every log line and
in error events the UI can show. Each turn records latency, time to first token, model calls, tokens and tool
calls/errors. They are logged as one structured line, saved with the reply and sent to the UI, which shows
them under each answer. Logs are text locally and JSON in production (`LOG_FORMAT=json`).

## Trade-offs and limits

- **The rate limiter is in memory**, per instance. That is right for one instance, and swapping in Redis is a
  small change when scaling out.
- **History is replayed as text.** Earlier turns are reloaded from the database without their tool calls or
  thinking, which keeps requests small and provider-neutral. The cost is that a follow-up cannot reuse an
  earlier tool result without calling the tool again.
- **The judge is a model.** It is told to judge only against the tool outputs, and its verdicts are
  structured, but it is still a second opinion, not ground truth. The deterministic scorers are the floor.
- **No tracing backend yet.** Request IDs and turn metrics cover most debugging. Distributed tracing
  (OpenTelemetry to a collector) is the next step once there is more than one backend instance.

## Running it

See the [README](../README.md) for setup, and [backend/evals](../backend/evals/README.md) for the eval suite.
For a look at the UI without any keys, run `npm run mock-api` and `npm run dev` in `frontend/`: the mock API
streams scripted answers in the real event protocol.
