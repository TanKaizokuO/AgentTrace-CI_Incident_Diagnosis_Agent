"""Compares the judge with human verdicts from a CSV."""

import csv
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from agenttrace.dataset.schema import GoldenCase
from agenttrace.evals.judge import judge
from agenttrace.evals.runner import CaseResult
from agenttrace.llm import ModelProvider

CALIBRATION = Path("evals/calibration.csv")
COLUMNS = ("id", "expected_cause", "proposed_cause", "human_match")
UNSURE = "u"


@dataclass(frozen=True)
class Row:
    id: str
    expected: str
    proposed: str
    human: bool


def _cell(text: str) -> str:
    """A spreadsheet must not run model text as a formula."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def write_sheet(path: Path, cases: Sequence[GoldenCase], results: Sequence[CaseResult]) -> int:
    """Pairs for a human to judge. The model judge's verdict is left out so it cannot steer."""
    if path.exists():
        raise ValueError(f"{path} exists; it may hold human verdicts, so it is not overwritten")
    expected = {c.id: c.expected_cause for c in cases if not c.refuse}
    rows = [r for r in results if r.cause and r.id in expected]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        for result in rows:
            writer.writerow([result.id, _cell(expected[result.id]), _cell(result.cause), ""])
    return len(rows)


@dataclass(frozen=True)
class Verdicts:
    rows: list[Row]
    unsure: int
    unanswered: int


def read_verdicts(path: Path) -> Verdicts:
    """Only y and n are verdicts. `u` (the person could not decide) and blank are counted."""
    if not path.exists():
        raise ValueError(
            f"{path} does not exist yet: there are no human verdicts, so the judge is not "
            "calibrated. Make it with `sheet`, then a person fills the human_match column (y/n)"
        )
    rows = []
    unsure = unanswered = 0
    with path.open(encoding="utf-8", newline="") as file:
        for number, record in enumerate(csv.DictReader(file), start=2):
            if not set(COLUMNS) <= set(record):
                raise ValueError(f"{path} needs the columns {', '.join(COLUMNS)}")
            human = (record["human_match"] or "").strip().lower()
            if not human:
                unanswered += 1
                continue
            if human == UNSURE:
                unsure += 1
                continue
            if human not in ("y", "n"):
                raise ValueError(f"{path}:{number}: human_match must be y, n or {UNSURE}")
            rows.append(
                Row(record["id"], record["expected_cause"], record["proposed_cause"], human == "y")
            )
    if not rows:
        raise ValueError(
            f"{path} has no human verdicts yet ({unsure} not sure, {unanswered} unanswered)"
        )
    return Verdicts(rows, unsure, unanswered)


def read_sheet(path: Path) -> list[Row]:
    return read_verdicts(path).rows


def agreement(human: Sequence[bool], model: Sequence[bool]) -> tuple[float, float | None]:
    """Raw agreement and Cohen's kappa. Kappa is undefined when both always say the same."""
    total = len(human)
    if total == 0 or total != len(model):
        raise ValueError("need one verdict of each kind per row")
    observed = sum(h == m for h, m in zip(human, model, strict=True)) / total
    yes_human, yes_model = sum(human) / total, sum(model) / total
    expected = yes_human * yes_model + (1 - yes_human) * (1 - yes_model)
    if expected >= 1:
        return observed, None
    return observed, (observed - expected) / (1 - expected)


async def calibrate(
    rows: Sequence[Row], make_provider: Callable[[str], ModelProvider]
) -> tuple[float, float | None]:
    verdicts = []
    for row in rows:
        reply = await judge(make_provider("_calibration"), row.expected, row.proposed)
        verdicts.append(reply.output.match)
    return agreement([r.human for r in rows], verdicts)
