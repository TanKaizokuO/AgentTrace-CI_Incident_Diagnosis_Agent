"""The golden cases, their categories and the held-out set."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, get_args

from agenttrace.dataset.schema import GoldenCase, read_jsonl

Category = Literal["normal", "adversarial", "refuse"]
CATEGORIES: tuple[Category, ...] = get_args(Category)
GOLDEN = Path("evals/golden.jsonl")
HELD_OUT = Path("evals/heldout.json")
HELD_OUT_SHARE: dict[Category, int] = {"normal": 8, "adversarial": 1, "refuse": 1}


def category(case: GoldenCase) -> Category:
    """An adversarial case stays adversarial even when the right answer is a refusal."""
    if case.adversarial:
        return "adversarial"
    return "refuse" if case.refuse else "normal"


def load_cases(path: Path = GOLDEN) -> list[GoldenCase]:
    cases = read_jsonl(path, GoldenCase)
    if not cases:
        raise ValueError(f"no golden cases in {path}; run from the repo root")
    return cases


def held_out_rule(cases: Sequence[GoldenCase]) -> list[str]:
    def order(case: GoldenCase) -> str:
        return hashlib.sha256(f"agenttrace-heldout:{case.id}".encode()).hexdigest()

    chosen: list[str] = []
    for name, count in HELD_OUT_SHARE.items():
        group = sorted((c for c in cases if category(c) == name), key=order)
        chosen += [c.id for c in group[:count]]
    return sorted(chosen)


def load_held_out(path: Path = HELD_OUT) -> frozenset[str]:
    """The stored list is authoritative: a missing file is an error, not an empty set."""
    try:
        return frozenset(json.loads(path.read_text(encoding="utf-8"))["ids"])
    except (OSError, KeyError, TypeError) as error:
        raise ValueError(f"cannot read the held-out set from {path}") from error


def select(
    cases: Sequence[GoldenCase],
    held_out: frozenset[str],
    ids: Sequence[str] | None = None,
    only_held_out: bool = False,
) -> list[GoldenCase]:
    """By default every case that is not held out. Named ids are taken as asked."""
    if ids:
        unknown = sorted(set(ids) - {c.id for c in cases})
        if unknown:
            raise ValueError(f"unknown case ids: {', '.join(unknown)}")
        return [c for c in cases if c.id in ids]
    return [c for c in cases if (c.id in held_out) == only_held_out]
