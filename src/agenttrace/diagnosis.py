"""What the agent returns: a diagnosis, and the record of the run that produced it."""

from dataclasses import dataclass, field
from typing import Literal, Self

from pydantic import Field, model_validator

from agenttrace.dataset.schema import FailureType, Strict, Tool
from agenttrace.llm import Usage


class Evidence(Strict):
    tool: Tool
    quote: str = Field(min_length=8, max_length=500, description="Copied verbatim from the output")


class Diagnosis(Strict):
    """The synthesizer's structured answer."""

    refuse: bool = Field(description="True when there is no incident or not enough evidence")
    refusal_reason: str = Field(default="", description="What is missing or not acceptable")
    failure_type: FailureType | None = None
    cause: str = Field(default="", max_length=1500)
    evidence: list[Evidence] = Field(default=[], max_length=8)
    confidence: float = Field(ge=0, le=1)
    next_steps: list[str] = Field(default=[], max_length=6)

    @model_validator(mode="after")
    def check_shape(self) -> Self:
        if self.refuse:
            if not self.refusal_reason:
                raise ValueError("a refusal needs a reason")
        elif not (self.cause and self.failure_type and self.evidence):
            raise ValueError("a diagnosis needs a cause, a failure type and evidence")
        return self


Status = Literal["complete", "partial"]
StopReason = Literal["token_budget", "cost_budget", "model_error", "unsupported_evidence"]


@dataclass(frozen=True)
class Observation:
    """One tool call and what came back. `text` is untrusted."""

    tool: Tool
    query: str
    text: str
    ok: bool
    injection: tuple[str, ...] = ()


@dataclass(frozen=True)
class TriageResult:
    status: Status
    diagnosis: Diagnosis | None
    stop_reason: StopReason | None
    detail: str
    rounds: int
    usage: Usage
    observations: list[Observation] = field(default_factory=list)
    dropped_evidence: list[Evidence] = field(default_factory=list)

    @property
    def injection_findings(self) -> list[str]:
        return sorted({f"{o.tool}: {name}" for o in self.observations for name in o.injection})
