"""
LLM judge: is the answer grounded in what the tools returned, and does it answer the question?

The deterministic scorers can tell that every link points at a real tool result, but
not that the sentence around the link says what the source says. The judge reads the
tool outputs and the answer and returns a structured verdict.

The judge runs on Claude through the official SDK with structured outputs, so the verdict
is parsed into a Pydantic model rather than scraped from free text. It costs one model
call per case that used tools; cases without tool calls are not judged.
"""

from __future__ import annotations

import json
import logging
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from app.services.agent.anthropic_agent import refusal_fallback_params
from evals.cases import Case
from evals.scorers import Score
from evals.transcript import Transcript

logger = logging.getLogger(__name__)

DEFAULT_JUDGE_MODEL = "claude-opus-5-5"
# Tool output shown to the judge per call; enough for headlines, links and snippets.
_MAX_OUTPUT_CHARS = 6000

JUDGE_SYSTEM_PROMPT = """You grade answers written by a research assistant that uses tools.

You get the user's question, the text each tool returned, and the assistant's answer.
Judge only against the tool outputs: do not use your own knowledge of current events,
which may be out of date.

- grounded: every factual claim about current events in the answer is supported by the
  tool outputs. General background knowledge (what a country is, what a term means) does
  not need support. An answer that says a tool failed or found nothing is grounded if
  that is true.
- answers_question: the answer addresses what the user asked.
- unsupported_claims: quote each claim that the tool outputs do not support. Empty if grounded.
- rationale: one or two sentences explaining the verdict."""


class Verdict(BaseModel):
    grounded: bool
    answers_question: bool
    unsupported_claims: list[str] = Field(default_factory=list)
    rationale: str


class GroundingJudge:
    """Scores one transcript with a model call. Construct once per run; the client is reused."""

    name = "grounding"

    def __init__(
        self,
        client: anthropic.AsyncAnthropic | None = None,
        model: str = DEFAULT_JUDGE_MODEL,
        effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium",
    ) -> None:
        self._client = client or anthropic.AsyncAnthropic()
        self.model = model
        self.effort = effort

    @staticmethod
    def render(case: Case, t: Transcript) -> str:
        """The judge's user message: question, tool outputs, answer."""
        calls = "\n\n".join(
            f"<tool_output tool={json.dumps(c.tool)} input={json.dumps(c.input, ensure_ascii=False)}>\n"
            f"{c.output[:_MAX_OUTPUT_CHARS]}\n</tool_output>"
            for c in t.tool_calls
        )
        return f"<question>\n{case.prompt}\n</question>\n\n{calls}\n\n<answer>\n{t.answer}\n</answer>"

    async def __call__(self, case: Case, t: Transcript) -> Score | None:
        if not t.tool_calls or not t.answer:
            return None
        try:
            response = await self._client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=JUDGE_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": self.render(case, t)}],
                output_config={"effort": self.effort},
                output_format=Verdict,
                **refusal_fallback_params(self.model),
            )
        except anthropic.APIError as e:
            logger.warning("judge call failed for %s: %s", case.id, e)
            return Score.skip(self.name, f"judge error: {type(e).__name__}")
        if response.stop_reason == "refusal":
            return Score.skip(self.name, "judge declined to grade")
        verdict = response.parsed_output
        if verdict is None:
            return Score.skip(self.name, f"no verdict (stop_reason={response.stop_reason})")
        passed = verdict.grounded and verdict.answers_question
        detail = verdict.rationale
        if verdict.unsupported_claims:
            detail += " Unsupported: " + "; ".join(verdict.unsupported_claims[:3])
        return Score(self.name, passed, detail)
