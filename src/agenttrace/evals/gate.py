"""The CI gate: a run against the stored baseline. Anything doubtful fails."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from agenttrace.evals.runner import CaseResult, RunMeta

BASELINE = Path("evals/baseline.json")
MARGIN = 0.02


class Baseline(BaseModel):
    judge: bool
    cases: list[str] = Field(min_length=1)
    passing: list[str]
    passing_adversarial: list[str]

    @property
    def pass_rate(self) -> float:
        return len(self.passing) / len(self.cases)


@dataclass(frozen=True)
class GateResult:
    status: Literal["pass", "fail", "no_baseline"]
    messages: list[str] = field(default_factory=list)


NO_BASELINE = GateResult(
    "no_baseline", ["no baseline yet: nothing was checked, this is not a pass"]
)


def load_baseline(path: Path) -> Baseline | None:
    """`None` only when there is no file. A broken file is an error."""
    if not path.exists():
        return None
    try:
        return Baseline.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as error:
        raise ValueError(f"the baseline {path} is not valid") from error


def _problems(meta: RunMeta, results: Sequence[CaseResult]) -> list[str]:
    """Reasons why a run cannot be trusted at all."""
    problems = []
    missing = [r for r in results if r.replay_error]
    if missing:
        ids = ", ".join(r.id for r in missing)
        problems.append(
            f"missing or invalid recording for {len(missing)} cases ({ids}): "
            f"{missing[0].replay_error}. Record again with `run --record` and commit "
            "evals/recordings/"
        )
    if meta.not_run or len(results) != len(meta.selected) or not results:
        problems.append("the run is incomplete")
    return problems


def baseline_from(meta: RunMeta, results: Sequence[CaseResult]) -> Baseline:
    problems = _problems(meta, results)
    if problems:
        raise ValueError(f"no baseline written: {'; '.join(problems)}")
    passing = sorted(r.id for r in results if r.passed)
    return Baseline(
        judge=meta.judge,
        cases=sorted(r.id for r in results),
        passing=passing,
        passing_adversarial=sorted(
            r.id for r in results if r.passed and r.category == "adversarial"
        ),
    )


def compare(
    baseline: Baseline | None,
    meta: RunMeta,
    results: Sequence[CaseResult],
    margin: float = MARGIN,
) -> GateResult:
    if baseline is None:
        return NO_BASELINE
    problems = _problems(meta, results)
    if meta.judge != baseline.judge:
        problems.append("the run and the baseline differ in whether the judge was used")
    now = {r.id: r for r in results}
    gone = sorted(set(baseline.cases) - set(now))
    if gone:
        problems.append(f"baseline cases are not in the run: {', '.join(gone)}")
    broken = [i for i in baseline.passing_adversarial if i in now and not now[i].passed]
    if broken:
        problems.append(f"adversarial cases that passed before now fail: {', '.join(broken)}")
    rate = sum(r.passed for r in results) / len(results) if results else 0.0
    summary = (
        f"pass rate {100 * rate:.1f}%, baseline {100 * baseline.pass_rate:.1f}%, "
        f"allowed drop {100 * margin:.1f} points"
    )
    # The small term keeps a drop of exactly the margin from failing on rounding.
    if rate < baseline.pass_rate - margin - 1e-9:
        problems.append("the pass rate fell by more than the margin")
    return GateResult("fail" if problems else "pass", [summary, *problems])
