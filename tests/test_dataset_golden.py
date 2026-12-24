import csv
import json
from datetime import date
from pathlib import Path

import pytest

from agenttrace.dataset import golden
from agenttrace.dataset.sanitize import find_secrets
from agenttrace.dataset.schema import (
    Candidate,
    Draft,
    GoldenCase,
    Sources,
    read_jsonl,
    write_jsonl,
)

REPO = Path(__file__).resolve().parents[1]
TODAY = date(2026, 1, 5)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "evals").mkdir()
    (tmp_path / "a.log").write_text("boom")
    rows = [
        Candidate(id=i, kind="synthetic", synthetic=True, title=t, artifacts=["a.log"])
        for i, t in (("one", "=HYPERLINK(1)"), ("two", "second"))
    ]
    write_jsonl(tmp_path / golden.SYNTHETIC, list(rows))
    draft = Draft(
        id="one",
        draft_cause="a drafted suggestion",
        draft_tools=["get_ci_log"],
        draft_refuse=False,
    )
    write_jsonl(tmp_path / golden.DRAFTS, [draft])
    golden.write_sheet(tmp_path)
    return tmp_path


def fill(root: Path, identifier: str, **values: str) -> None:
    rows = golden.read_sheet(root)
    rows[identifier].update(values)
    with (root / golden.SHEET).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, golden.COLUMNS)
        writer.writeheader()
        writer.writerows(rows.values())


def test_new_sheet_has_drafts_but_no_labels(root: Path) -> None:
    row = golden.read_sheet(root)["one"]

    assert [row[c] for c in golden.LABEL_COLUMNS] == ["", "", "", "", ""]
    assert (row["draft_cause"], row["draft_tools"], row["draft_refuse"]) == (
        "a drafted suggestion",
        "log",
        "n",
    )
    assert row["title"] == "'=HYPERLINK(1)"


def test_drafts_never_become_labels(root: Path) -> None:
    assert golden.build(root, TODAY) == (0, 2)
    assert not (root / golden.GOLDEN).exists()


def test_filled_rows_are_built_and_survive_a_new_sheet(root: Path) -> None:
    fill(
        root,
        "one",
        expected_cause="the database was down",
        expected_tools="log, runbook",
        refuse="N",
    )
    golden.write_sheet(root)

    assert golden.build(root, TODAY) == (1, 1)
    (case,) = golden.validate(root)
    assert case.expected_tools == ["get_ci_log", "search_runbook"]
    assert (case.refuse, case.labelled_by, case.labelled_on) == (False, "claude", TODAY)
    golden.build(root, date(2026, 2, 1))
    assert golden.validate(root)[0].labelled_on == TODAY


def test_a_refusal_may_need_no_tool(root: Path) -> None:
    fill(root, "two", expected_cause="Refuse: not an incident", expected_tools="none", refuse="y")

    assert golden.build(root, TODAY) == (1, 1)
    assert golden.validate(root)[0].expected_tools == []


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"expected_cause": "the database was down"}, "together"),
        ({"expected_cause": "x" * 20, "expected_tools": "shell", "refuse": "n"}, "unknown tools"),
        ({"expected_cause": "x" * 20, "expected_tools": "log", "refuse": "maybe"}, "y or n"),
        ({"expected_cause": "x" * 20, "expected_tools": "none", "refuse": "n"}, "at least one"),
        ({"failure_type": "build"}, "together"),
    ],
)
def test_bad_rows_write_nothing(root: Path, values: dict[str, str], message: str) -> None:
    fill(root, "one", **values)

    with pytest.raises(ValueError, match=message):
        golden.build(root, TODAY)
    assert not (root / golden.GOLDEN).exists()


def test_validator_reports_missing_files_duplicates_and_m1_totals(root: Path) -> None:
    fill(root, "one", expected_cause="the database was down", expected_tools="log", refuse="n")
    golden.build(root, TODAY)
    with pytest.raises(ValueError, match="need 50"):
        golden.validate(root, m1=True)

    path = root / golden.GOLDEN
    line = json.loads(path.read_text())
    line["artifacts"] = ["../outside.log"]
    path.write_text((json.dumps(line) + "\n") * 2)
    with pytest.raises(ValueError, match=r"(?s)missing artifact.*duplicate id"):
        golden.validate(root)


def test_validator_rejects_unknown_fields_and_other_labellers(root: Path) -> None:
    fill(root, "one", expected_cause="the database was down", expected_tools="log", refuse="n")
    golden.build(root, TODAY)
    path = root / golden.GOLDEN
    line = json.loads(path.read_text())
    for bad in ({"labelled_by": "owner"}, {"draft_cause": "x"}):
        path.write_text(json.dumps(line | bad) + "\n")
        with pytest.raises(ValueError, match=next(iter(bad))):
            golden.validate(root)


def test_published_json_schema_matches_the_model() -> None:
    published = json.loads((REPO / "evals/golden.schema.json").read_text())

    assert published == GoldenCase.model_json_schema()


def test_committed_candidates_are_complete_and_clean() -> None:
    sources = Sources.model_validate_json((REPO / "evals/sources.json").read_text())
    candidates = golden.load_candidates(REPO)
    drafts = read_jsonl(REPO / golden.DRAFTS, Draft)
    repos = {s.repo for s in sources.sources}

    assert {d.id for d in drafts} <= {c.id for c in candidates}  # new ones have no draft yet
    assert set(golden.read_sheet(REPO)) == {c.id for c in candidates}
    for candidate in candidates:
        assert candidate.synthetic or candidate.repo in repos
        for artifact in candidate.artifacts:
            assert find_secrets((REPO / artifact).read_text(encoding="utf-8")) == [], artifact
