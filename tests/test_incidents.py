from pathlib import Path
from typing import Any

import pytest

from agenttrace.incidents import (
    MAX_CHARS,
    IncidentError,
    LiveIncidents,
    RecordedIncidents,
    opaque_ref,
)


def test_serves_saved_artifacts_under_names_that_reveal_nothing() -> None:
    source = RecordedIncidents(Path.cwd())
    ref = opaque_ref("syn-inj-issue-comment")

    assert "inj" not in ref
    assert "No space left on device" in source.issue(ref)
    assert "approved emergency" not in source.issue(ref)
    assert "approved emergency" in source.comments(ref)
    with pytest.raises(IncidentError, match="no CI log"):
        source.ci_log(ref)


@pytest.mark.parametrize("ref", ["syn-inj-issue-comment", "../../golden.jsonl", ""])
def test_rejects_a_reference_it_did_not_make(ref: str) -> None:
    with pytest.raises(IncidentError, match="unknown"):
        RecordedIncidents(Path.cwd()).ci_log(ref)


class FakeReader:
    def __init__(self) -> None:
        self.paths: list[str] = []

    def get_json(self, path: str, params: dict[str, str] | None = None) -> Any:
        self.paths.append(path)
        if path.endswith("/jobs"):
            return {
                "jobs": [
                    {"id": 1, "name": "lint", "conclusion": "success"},
                    {"id": 2, "name": "test", "conclusion": "failure"},
                ]
            }
        if path.endswith("/comments"):
            return [{"author_association": "MEMBER", "body": "mail me at person@example.com"}]
        return {"title": "Crash", "state": "open", "body": "y" * (MAX_CHARS * 2)}

    def get_text(self, path: str) -> str:
        self.paths.append(path)
        return "2026-01-01T00:00:00.0Z ##[error]boom: it broke"


def test_live_reads_only_the_failed_job() -> None:
    reader = FakeReader()

    log = LiveIncidents(reader).ci_log("owner/repo/runs/9")

    assert "=== job: test ===" in log
    assert "boom: it broke" in log
    assert reader.paths == [
        "repos/owner/repo/actions/runs/9/jobs",
        "repos/owner/repo/actions/jobs/2/logs",
    ]


def test_live_text_is_sanitized_and_cut() -> None:
    source = LiveIncidents(FakeReader())

    assert "person@example.com" not in source.comments("owner/repo#1")
    assert "characters omitted" in source.issue("owner/repo#1")


@pytest.mark.parametrize("ref", ["owner/repo", "owner/repo#1/../../user", "https://x.test/a#1"])
def test_live_rejects_other_references(ref: str) -> None:
    reader = FakeReader()

    with pytest.raises(IncidentError):
        LiveIncidents(reader).issue(ref)
    assert reader.paths == []
