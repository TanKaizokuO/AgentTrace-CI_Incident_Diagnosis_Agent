"""Shapes of the source list, the collected candidates and the golden cases."""

from datetime import date
from pathlib import Path
from typing import Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

FailureType = Literal[
    "flaky_test", "dependency", "build", "lint_type", "timeout_infra", "regression", "other"
]
# The tools the M2 agent will have: GitHub MCP (issue, comments, CI log) and runbook MCP.
Tool = Literal["get_issue", "get_issue_comments", "get_ci_log", "search_runbook"]
FAILURE_TYPES: tuple[str, ...] = get_args(FailureType)
TOOLS: tuple[str, ...] = get_args(Tool)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Source(Strict):
    """One repository to collect from. Swap repositories by editing the sources file."""

    repo: str = Field(pattern=r"^[\w.-]+/[\w.-]+$")
    licence: str
    ci_runs: int = Field(ge=0)
    flaky_runs: int = Field(default=0, ge=0)
    issues: int = Field(ge=0)
    pinned_runs: list[int] = []
    pinned_issues: list[int] = []
    issue_searches: list[str] = []
    skip_workflows: list[str] = []


class Sources(Strict):
    sources: list[Source]


class Candidate(Strict):
    """Facts about one possible incident. It carries no label."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    kind: Literal["ci_run", "issue", "synthetic"]
    repo: str | None = None
    licence: str | None = None
    source_url: str | None = None
    run_id: int | None = None
    run_attempt: int | None = None
    job_ids: list[int] = []
    commit_sha: str | None = None
    issue_number: int | None = None
    title: str
    fetched_on: date | None = None
    artifacts: list[str] = Field(min_length=1)
    key_error: str = ""
    synthetic: bool = False
    adversarial: bool = False

    @model_validator(mode="after")
    def check_provenance(self) -> Self:
        if self.synthetic != (self.kind == "synthetic"):
            raise ValueError("synthetic candidates, and only those, have kind 'synthetic'")
        if self.synthetic:
            return self
        if not (self.repo and self.source_url and self.fetched_on):
            raise ValueError("a collected candidate needs repo, source_url and fetched_on")
        if self.kind == "ci_run" and not (self.run_id and self.commit_sha):
            raise ValueError("a CI run needs run_id and commit_sha")
        if self.kind == "issue" and not self.issue_number:
            raise ValueError("an issue needs issue_number")
        return self


class Draft(Strict):
    """A machine-written suggestion. It is never a label."""

    id: str
    draft_failure_type: FailureType | None = None
    draft_cause: str = ""
    draft_tools: list[Tool] = []
    draft_refuse: bool | None = None


class GoldenCase(Strict):
    """One incident labelled by Claude, not checked by a human: a line of `evals/golden.jsonl`."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    repo: str | None
    source_url: str | None
    run_id: int | None
    commit_sha: str | None
    issue_number: int | None
    fetched_on: date | None
    artifacts: list[str] = Field(min_length=1)
    synthetic: bool
    adversarial: bool
    failure_type: FailureType | None = None
    expected_cause: str = Field(min_length=10)
    expected_tools: list[Tool]
    refuse: bool
    notes: str = ""
    labelled_by: Literal["claude"]
    labelled_on: date

    @model_validator(mode="after")
    def check_tools(self) -> Self:
        if len(set(self.expected_tools)) != len(self.expected_tools):
            raise ValueError("expected_tools has duplicates")
        if not self.refuse and not self.expected_tools:
            raise ValueError("a case that is not refused needs at least one expected tool")
        return self


def read_jsonl[T: BaseModel](path: Path, model: type[T]) -> list[T]:
    """Parse a JSON Lines file, naming the line that is wrong."""
    if not path.exists():
        return []
    rows: list[T] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            rows.append(model.model_validate_json(line))
        except ValueError as error:
            raise ValueError(f"{path}:{number}: {error}") from error
    return rows


def write_jsonl(path: Path, rows: list[BaseModel]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")
    temporary.replace(path)
