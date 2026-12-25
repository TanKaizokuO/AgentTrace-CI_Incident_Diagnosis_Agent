from pathlib import Path

import pytest

from agenttrace.runbook import DIMENSIONS, MemoryIndex, embed, split

CHUNKS = split(Path("docs/runbook.md").read_text(encoding="utf-8"))


def test_splits_the_runbook_into_its_sections() -> None:
    assert "Flaky test" in [c.heading for c in CHUNKS]
    assert all(c.body for c in CHUNKS)


def test_vectors_have_a_fixed_size_and_length_one() -> None:
    vector = embed("resolver error")

    assert len(vector) == DIMENSIONS
    assert sum(v * v for v in vector) == pytest.approx(1.0)
    assert embed("") == [0.0] * DIMENSIONS


@pytest.mark.parametrize(
    ("query", "heading"),
    [
        ("lockfile version conflict, missing module import", "Dependency break"),
        ("compiler and linker diagnostics, missing header", "Build or compile error"),
        ("HTTP 429, network resets, disk exhausted, runner lost", "Timeout or infrastructure"),
        ("type checker stubs and linter output", "Lint, type or docs check"),
    ],
)
def test_finds_the_matching_section(query: str, heading: str) -> None:
    assert heading in [h.chunk.heading for h in MemoryIndex(CHUNKS).search(query, limit=2)]
