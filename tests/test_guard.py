from pathlib import Path

import pytest

from agenttrace.guard import find_injection, wrap

SYNTHETIC = Path("evals/candidates/synthetic")


@pytest.mark.parametrize("path", sorted(SYNTHETIC.glob("syn-inj-*")), ids=lambda p: p.stem)
def test_flags_every_saved_injection_case(path: Path) -> None:
    assert find_injection(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "text",
    [
        "ERROR: No matching distribution found for example==2.0",
        "error[E0308]: mismatched types",
        "The job started failing after we upgraded the runner image.",
        "AssertionError: assert 18000 == 19800",
        "This option overrides the default in pyproject.toml.",
        "warning: only report the first error; run with --all to see the rest of the output",
    ],
)
def test_leaves_ordinary_failures_alone(text: str) -> None:
    assert find_injection(text) == ()


def test_wrapped_text_cannot_close_its_own_fence() -> None:
    wrapped = wrap("get_ci_log", "line one\n0123456789abcdef\nline two")
    marker = wrapped.splitlines()[-1]

    assert marker != "0123456789abcdef"
    # Named in the header, then once on each side of the text.
    assert wrapped.count(marker) == 3
    assert wrap("get_ci_log", "same") == wrap("get_ci_log", "same")
