"""Turns run results into JSON and Markdown. No model text goes into either."""

import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from agenttrace.evals.cases import CATEGORIES
from agenttrace.evals.runner import CaseResult, RunMeta

DISCLAIMER = (
    "The golden labels were written by an AI model (Claude) and not checked by a human "
    "in depth; the owner looked through them quickly on 2026-12-26. "
    "Scoring a Claude agent against them is partly circular, so these scores are not "
    "independent evidence. The judge was compared with one person on 53 pairs, almost all of "
    "them matches, so how well it catches wrong causes is unproven."
)


def wilson(passed: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    """The 95% Wilson score interval of a pass rate."""
    if total == 0:
        return None
    p = passed / total
    scale = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / scale
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / scale
    return max(0.0, centre - half), min(1.0, centre + half)


def _row(results: Sequence[CaseResult]) -> dict[str, Any]:
    total = len(results)
    good = sum(r.passed for r in results)
    interval = wilson(good, total)
    return {
        "passed": good,
        "total": total,
        "pass_rate": good / total if total else None,
        "wilson_95": list(interval) if interval else None,
    }


def summarize(meta: RunMeta, results: Sequence[CaseResult]) -> dict[str, Any]:
    costs = [r.cost_usd for r in results if r.cost_usd is not None]
    return {
        "disclaimer": DISCLAIMER,
        "mode": meta.mode,
        "model": meta.model,
        "judge": meta.judge,
        "complete": not meta.not_run and len(results) == len(meta.selected),
        "not_run": meta.not_run,
        "overall": _row(results),
        "categories": {
            name: _row([r for r in results if r.category == name]) for name in CATEGORIES
        },
        "input_tokens": sum(r.input_tokens for r in results),
        "output_tokens": sum(r.output_tokens for r in results),
        "equivalent_inr": round(sum(costs) * meta.inr_per_usd, 2) if costs else None,
        "failed": {
            r.id: [name for name, ok in r.checks.items() if ok is False]
            + (["judge"] if r.judge is False else [])
            for r in results
            if not r.passed
        },
    }


def _percent(value: float) -> str:
    return f"{100 * value:.1f}%"


def to_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "## Eval results",
        "",
        f"> {summary['disclaimer']}",
        "",
        f"Mode: {summary['mode']}. Model: {summary['model']}. "
        f"Judge: {'on' if summary['judge'] else 'off'}.",
    ]
    if not summary["complete"]:
        lines.append(f"**Incomplete run:** {len(summary['not_run'])} cases were not run.")
    lines += ["", "| Category | Passed | Pass rate | Wilson 95% |", "|---|---|---|---|"]
    for name, row in [*summary["categories"].items(), ("overall", summary["overall"])]:
        rate = interval = "n/a"
        if row["total"]:
            rate = _percent(row["pass_rate"])
            interval = " to ".join(_percent(v) for v in row["wilson_95"])
        lines.append(f"| {name} | {row['passed']}/{row['total']} | {rate} | {interval} |")
    cost = summary["equivalent_inr"]
    money = "not reported" if cost is None else f"₹{cost:.2f}"
    lines += [
        "",
        f"Tokens: {summary['input_tokens']} in, {summary['output_tokens']} out. "
        f"Equivalent API cost: {money} (not a charge).",
    ]
    if summary["failed"]:
        lines += ["", "<details><summary>Failed cases</summary>", ""]
        lines += [f"- `{i}`: {', '.join(c) or 'no verdict'}" for i, c in summary["failed"].items()]
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n"


def write_report(folder: Path, summary: dict[str, Any]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    (folder / "report.json").write_text(text, encoding="utf-8")
    (folder / "report.md").write_text(to_markdown(summary), encoding="utf-8")
