"""The labelling sheet, and the golden file built from it.

Claude, an AI model, wrote the labels in the sheet; no human has checked them in depth.
Draft suggestions live in separate `draft_*` columns and are never copied into a label.
"""

import csv
import re
from datetime import date
from pathlib import Path

from agenttrace.dataset.collect import CANDIDATES
from agenttrace.dataset.schema import (
    FAILURE_TYPES,
    TOOLS,
    Candidate,
    Draft,
    GoldenCase,
    read_jsonl,
    write_jsonl,
)

SYNTHETIC = Path("evals/candidates/synthetic.jsonl")
DRAFTS = Path("evals/candidates/drafts.jsonl")
SHEET = Path("evals/labelling.csv")
GOLDEN = Path("evals/golden.jsonl")
M1_MINIMUM = 50

LABEL_COLUMNS = ("expected_cause", "expected_tools", "refuse", "failure_type", "notes")
# Label columns come early so they are on screen without scrolling.
COLUMNS = (
    "id",
    "read_this",
    *LABEL_COLUMNS,
    "title",
    "key_error",
    "draft_cause",
    "draft_tools",
    "draft_refuse",
    "draft_failure_type",
    "source_url",
)
TOOL_ALIASES = {
    "issue": "get_issue",
    "comments": "get_issue_comments",
    "log": "get_ci_log",
    "runbook": "search_runbook",
}
_SHORT = {long: short for short, long in TOOL_ALIASES.items()}
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def load_candidates(root: Path) -> list[Candidate]:
    rows = read_jsonl(root / CANDIDATES, Candidate) + read_jsonl(root / SYNTHETIC, Candidate)
    repeated = {r.id for i, r in enumerate(rows) if r.id in {x.id for x in rows[:i]}}
    if repeated:
        raise ValueError(f"duplicate candidate ids: {sorted(repeated)}")
    return rows


def _safe_cell(value: str) -> str:
    """Stop a spreadsheet from running fetched text as a formula."""
    value = " ".join(value.split())
    return f"'{value}" if value.startswith(_FORMULA) else value


def read_sheet(root: Path) -> dict[str, dict[str, str]]:
    path = root / SHEET
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = {"id", *LABEL_COLUMNS} - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{SHEET} lost columns {sorted(missing)}; save it as comma-separated")
        return {row["id"]: {k: (v or "").strip() for k, v in row.items() if k} for row in reader}


def write_sheet(root: Path) -> int:
    filled = read_sheet(root)
    candidates = load_candidates(root)
    orphans = sorted(
        identifier
        for identifier, row in filled.items()
        if identifier not in {c.id for c in candidates} and any(row[c] for c in LABEL_COLUMNS)
    )
    if orphans:
        raise ValueError(f"not overwriting: labelled rows with no candidate: {orphans}")
    drafts = {d.id: d for d in read_jsonl(root / DRAFTS, Draft)}
    path = root / SHEET
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        writer.writeheader()
        for candidate in candidates:
            draft = drafts.get(candidate.id) or Draft(id=candidate.id)
            old = filled.get(candidate.id, {})
            refuse = {None: "", True: "y", False: "n"}[draft.draft_refuse]
            writer.writerow(
                {
                    "id": candidate.id,
                    "read_this": candidate.artifacts[0],
                    **{column: old.get(column, "") for column in LABEL_COLUMNS},
                    "title": _safe_cell(candidate.title),
                    "key_error": _safe_cell(candidate.key_error),
                    "draft_cause": _safe_cell(draft.draft_cause),
                    "draft_tools": " ".join(_SHORT[t] for t in draft.draft_tools),
                    "draft_refuse": refuse,
                    "draft_failure_type": draft.draft_failure_type or "",
                    "source_url": candidate.source_url or "",
                }
            )
    temporary.replace(path)
    return len(candidates)


def _parse_tools(value: str) -> list[str]:
    words = [w for w in re.split(r"[\s,;+|]+", value.lower()) if w]
    if words == ["none"]:
        return []
    tools = [TOOL_ALIASES.get(w, w) for w in words]
    unknown = [t for t in tools if t not in TOOLS]
    if unknown:
        raise ValueError(f"unknown tools {unknown}; use {' '.join(TOOL_ALIASES)} or none")
    return list(dict.fromkeys(tools))


def _parse_refuse(value: str) -> bool:
    answers = {"y": True, "yes": True, "true": True, "n": False, "no": False, "false": False}
    if value.lower() not in answers:
        raise ValueError(f"refuse must be y or n, not {value!r}")
    return answers[value.lower()]


def build(root: Path, today: date) -> tuple[int, int]:
    """Write the golden file from complete rows. Returns (built, still empty)."""
    rows = read_sheet(root)
    candidates = {c.id: c for c in load_candidates(root)}
    existing = {c.id: c for c in read_jsonl(root / GOLDEN, GoldenCase)}
    cases: list[GoldenCase] = []
    errors: list[str] = []
    waiting = 0
    for identifier, row in rows.items():
        given = [row["expected_cause"], row["expected_tools"], row["refuse"]]
        if not any(given) and not row["failure_type"]:
            waiting += 1
            continue
        try:
            if not all(given):
                raise ValueError("fill expected_cause, expected_tools and refuse together")
            candidate = candidates[identifier]
            failure_type = row["failure_type"] or None
            if failure_type and failure_type not in FAILURE_TYPES:
                raise ValueError(f"failure_type must be one of {', '.join(FAILURE_TYPES)}")
            data = {
                **candidate.model_dump(
                    include={
                        "id",
                        "repo",
                        "source_url",
                        "run_id",
                        "commit_sha",
                        "issue_number",
                        "fetched_on",
                        "artifacts",
                        "synthetic",
                        "adversarial",
                    }
                ),
                "failure_type": failure_type,
                "expected_cause": row["expected_cause"],
                "expected_tools": _parse_tools(row["expected_tools"]),
                "refuse": _parse_refuse(row["refuse"]),
                "notes": row["notes"],
                "labelled_by": "claude",
                "labelled_on": today,
            }
            case = GoldenCase.model_validate(data)
        except KeyError:
            errors.append(f"{identifier}: no such candidate")
            continue
        except ValueError as error:
            errors.append(f"{identifier}: {error}")
            continue
        old = existing.get(identifier)
        if old and old == case.model_copy(update={"labelled_on": old.labelled_on}):
            case = old
        cases.append(case)
    if errors:
        raise ValueError("nothing written:\n" + "\n".join(errors))
    dropped = sorted(set(existing) - {c.id for c in cases})
    if dropped:
        raise ValueError(f"nothing written: the sheet no longer labels {dropped}")
    if cases:
        write_jsonl(root / GOLDEN, list(cases))
    return len(cases), waiting


def validate(root: Path, *, m1: bool = False) -> list[GoldenCase]:
    path = root / GOLDEN
    if not path.exists():
        raise ValueError(f"{GOLDEN} does not exist yet: nothing has been labelled")
    cases = read_jsonl(path, GoldenCase)
    problems: list[str] = []
    seen: set[str] = set()
    for case in cases:
        if case.id in seen:
            problems.append(f"{case.id}: duplicate id")
        seen.add(case.id)
        for artifact in case.artifacts:
            resolved = (root / artifact).resolve()
            if not (resolved.is_relative_to(root.resolve()) and resolved.is_file()):
                problems.append(f"{case.id}: missing artifact {artifact}")
    if m1:
        if len(cases) < M1_MINIMUM:
            problems.append(f"{len(cases)} cases, need {M1_MINIMUM}")
        if not any(c.adversarial for c in cases):
            problems.append("no adversarial case")
        if not any(c.refuse for c in cases):
            problems.append("no refuse case")
    if problems:
        raise ValueError("\n".join(problems))
    return cases
