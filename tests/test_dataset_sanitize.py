import pytest

from agenttrace.dataset.sanitize import find_secrets, sanitize
from agenttrace.dataset.trim import MAX_LINES, excerpt, key_error, strip_timestamps

# Built at run time so that no scanner sees a token-shaped literal in the repository.
GITHUB_TOKEN = "ghp_" + "a1B2" * 9
API_KEY = "sk-" + "a1B2" * 8


def test_credentials_and_identities_are_removed() -> None:
    text = (
        f"token={GITHUB_TOKEN}\nOPENAI_API_KEY: {API_KEY}\n"
        "remote https://bob:hunter2x@example.com/r.git\n"
        "mail jane.doe@example.org\n"
        "path /home/janedoe/proj and C:\\Users\\janedoe\\x and /home/runner/work\n"
        "clone https://github.com/janedoe/pandas and https://github.com/pandas-dev/pandas\n"
        "Co-authored-by: Jane Doe <jane.doe@example.org>\n"
        "\x1b[31mred\x1b[0m JaneDoe-fork\n"
    )

    clean = sanitize(text, ["janedoe"])

    for leaked in (GITHUB_TOKEN, API_KEY, "hunter2x", "jane.doe", "/home/jane", "Jane Doe"):
        assert leaked not in clean
    assert "Users\\<user>\\x" in clean
    assert "/home/runner/work" in clean
    assert "github.com/<user>/pandas" in clean
    assert "github.com/pandas-dev/pandas" in clean
    assert "red JaneDoe-fork" in clean  # part of a longer word, so not the username
    assert find_secrets(clean) == []


@pytest.mark.parametrize(
    "kept",
    ["@vitejs/plugin-react", "@pytest.mark.slow", "vite@6.0.0", "@dataclass(frozen=True)"],
)
def test_code_that_looks_like_a_mention_survives(kept: str) -> None:
    assert sanitize(f"see {kept} here", prose=True) == f"see {kept} here"


def test_mentions_are_removed_from_prose_but_not_code() -> None:
    clean = sanitize("thanks @octocat.\n```\n@property\n```\n", prose=True)

    assert "octocat" not in clean
    assert "@property" in clean


def test_excerpt_keeps_the_failure_and_drops_the_bulk() -> None:
    log = (
        "\n".join(
            f"2026-01-01T00:00:{i % 60:02}.1234567Z line {i}"
            if i != 500
            else "2026-01-01T00:00:00.0Z E       AssertionError: boom"
            for i in range(2000)
        )
        + "\n2026-01-01T00:01:00.0Z ##[error]Process completed with exit code 1."
    )
    lines = strip_timestamps(log)

    text = excerpt(lines)

    assert "AssertionError: boom" in text
    assert "exit code 1" in text
    assert "lines omitted" in text
    assert "2026-01-01" not in text
    assert len(text.splitlines()) <= MAX_LINES + 10
    assert key_error(lines) == "E       AssertionError: boom"


def test_excerpt_without_markers_keeps_the_tail() -> None:
    text = excerpt([f"line {i}" for i in range(1000)])

    assert text.endswith("line 999")
    assert "line 0\n" not in text


def test_a_bare_exit_code_keeps_more_context() -> None:
    lines = [f"line {i}" for i in range(300)] + ["##[error]Process completed with exit code 1."]

    assert "line 200\n" in excerpt(lines)


def test_key_error_prefers_the_failing_test_over_debug_noise() -> None:
    lines = ["DEBUG config: error: no file", "✘ Build error: expected", " FAIL  a.spec.ts > b"]

    assert key_error(lines) == "FAIL  a.spec.ts > b"
