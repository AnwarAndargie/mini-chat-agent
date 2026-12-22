# Agent evals

A small, opinionated eval harness for the chat agent. It runs real agent turns from a golden dataset, scores
each turn with deterministic checks and, optionally, an LLM judge, and prints a report you can diff between
models, prompts and tool changes.

```bash
cd backend
python -m evals.run                                  # every case, on LLM_PROVIDER
python -m evals.run --category trends --provider anthropic
python -m evals.run --case news-keyword --judge      # add the grounding judge
python -m evals.run --out evals/reports/run.json --markdown evals/reports/run.md --fail-under 0.8
```

It reads `backend/.env` like the API does: the provider and its key, `TAVILY_API_KEY` and `MCP_URL`. Each
case is one real agent turn, so a full run costs model calls (and Tavily credits); narrow the run with `--case`
or `--category` while iterating. The judge adds one Claude call per case that used a tool.

## What is scored

| Scorer | Passes when | Model call |
|---|---|---|
| `completed` | the turn finished with a non-empty answer | no |
| `tool_choice` | a tool from `tools_any` was used, or none when `no_tools` is set | no |
| `tool_arguments` | for each checked tool the agent called, some call's argument matches the pattern | no |
| `citations` | every markdown link in the answer is a URL a tool returned; with `must_cite`, at least one link | no |
| `answer_content` | the answer matches each `answer_matches` pattern | no |
| `tool_errors` | no tool call failed | no |
| `tool_budget` | at most `max_tool_calls` tool calls | no |
| `grounding` (`--judge`) | an LLM judge finds the answer supported by the tool outputs and on the question | yes |

A check that does not apply is skipped, not failed: `tool_choice` is skipped when none of the expected tools
was offered (for example, no Tavily key), and `tool_arguments` only checks the tools the agent actually chose.
A case passes when none of its checks fails.

`citations` is the cheap half of grounding: it catches invented URLs on every run without a model call. The judge
covers the other half, whether the sentence around a link says what the source says. It runs on Claude
(`claude-opus-5-5` by default, `--judge-model` or `EVAL_JUDGE_MODEL` to change it) with structured outputs, so its
verdict is a validated object (`grounded`, `answers_question`, `unsupported_claims`, `rationale`), and it is told
to judge only against the tool outputs, not its own knowledge of current events.

## The dataset

`datasets/golden.jsonl` holds one case per line, validated on load (unknown fields are errors):

```json
{"id": "trends-uk", "category": "trends", "prompt": "What are people in the UK searching for today?",
 "expect": {"tools_any": ["get_trending_terms"],
            "arguments": [{"tool": "get_trending_terms", "field": "geo", "pattern": "^(GB|UK|United Kingdom)$"}],
            "max_tool_calls": 6}}
```

Cases cover trends by country, the four news tools, web search, questions that need no tool, and follow-ups
that depend on the conversation history. Live news changes daily, so cases check behaviour (which tool, which
arguments, whether sources are real), never specific headlines.

## Layout

| File | Role |
|---|---|
| `cases.py` | dataset schema and loader |
| `transcript.py` | records one turn from the agent's event stream (answer, tool calls with their output, metrics) |
| `scorers.py` | deterministic scorers |
| `judge.py` | grounding judge (Claude, structured output) |
| `runner.py` | runs cases concurrently and aggregates the report (pass rates by scorer and category, latency, tokens) |
| `report.py`, `run.py` | Markdown report and command line |

The runner takes any function that streams the agent event protocol, so `tests/test_evals.py` exercises the
whole pipeline (dataset, scorers, runner, judge request and parsing, CLI) offline with no API key.

## In CI

`.github/workflows/evals.yml` runs the suite on demand (Actions → Agent evals → Run workflow) with the provider,
category and judge as inputs, and uploads the JSON and Markdown reports as an artifact. It needs repository
secrets for the chosen provider (`ANTHROPIC_API_KEY` or `GEMINI_API_KEY`) and, for the tool cases,
`TAVILY_API_KEY`. The job builds and starts the MCP server from `google-news-trends-mcp/`. Workflow inputs
reach the shell through environment variables, never by interpolation into the script.
