"""
Eval cases: what the agent is asked, and what a good turn looks like.

Cases live in a JSON Lines file, one case per line, validated on load so a typo in
the dataset fails loudly instead of silently skipping a check.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

DEFAULT_DATASET = Path(__file__).parent / "datasets" / "golden.jsonl"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ArgumentCheck(_Strict):
    """At least one call to `tool` has an argument `field` matching `pattern` (case-insensitive)."""

    tool: str
    field: str
    pattern: str

    @field_validator("pattern")
    @classmethod
    def _compiles(cls, v: str) -> str:
        re.compile(v)
        return v


class Expectations(_Strict):
    # The agent calls at least one of these tools.
    tools_any: tuple[str, ...] = ()
    # The agent answers without any tool call.
    no_tools: bool = False
    arguments: tuple[ArgumentCheck, ...] = ()
    # The answer cites at least one source as a markdown link.
    must_cite: bool = False
    # Regular expressions the answer must match (case-insensitive).
    answer_matches: tuple[str, ...] = ()
    max_tool_calls: int | None = Field(None, ge=0)


class HistoryMessage(_Strict):
    role: Literal["user", "assistant"]
    content: str


class Case(_Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    category: str
    prompt: str = Field(min_length=1)
    history: tuple[HistoryMessage, ...] = ()
    expect: Expectations = Expectations()


class DatasetError(ValueError):
    """The dataset file is malformed."""


def load_cases(path: Path = DEFAULT_DATASET) -> list[Case]:
    """Read and validate a JSON Lines dataset. Blank lines are skipped."""
    cases: list[Case] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            cases.append(Case.model_validate(json.loads(line)))
        except (json.JSONDecodeError, ValidationError) as e:
            raise DatasetError(f"{path.name}:{lineno}: {e}") from e
    ids = [c.id for c in cases]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise DatasetError(f"{path.name}: duplicate case ids: {', '.join(duplicates)}")
    return cases
