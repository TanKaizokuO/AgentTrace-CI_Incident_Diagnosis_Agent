"""Cut a whole Actions job log down to the lines around its failure."""

import re
from collections.abc import Sequence

MAX_LINES = 140
MAX_LINE_CHARS = 400
MAX_CHARS = 12_000

_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_TIMESTAMP = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ?")
_STRONG = re.compile(
    r"(?:^ERROR: |##\[error\]|\berror(?:\[\w+\])?:|\berror TS\d+|^\s*FAILED\b|\bFAIL\b|panicked at|"
    r"Traceback \(most recent|AssertionError|\bfatal:|ERR_[A-Z_]{4,}|test result: FAILED|"
    r"Segmentation fault|No solution found|ninja: build stopped|timed out|^E {3}|"
    r"^\s*[\u2718\u2717\u00d7] |\brequest failed\b|outcome=failure;)"
)
_EXIT_ONLY = re.compile(r"Process completed with exit code|The operation was canceled")
# Lines that name a failing test or compiler diagnostic, which beat any earlier generic match.
_HEADLINE = re.compile(r"^ERROR: |^\s*FAIL(?:ED)?\b|\berror TS\d+|\berror\[E\d+\]")
# Debug chatter and diff lines often contain the word `error` without being the failure.
_NOT_A_HEADLINE = re.compile(r"^\s*(?:DEBUG\b|TRACE\b|\+)|##\[end-action")


def strip_timestamps(log: str) -> list[str]:
    return [_TIMESTAMP.sub("", _ANSI.sub("", line)) for line in log.splitlines()]


def _strong_lines(lines: Sequence[str]) -> list[int]:
    return [i for i, line in enumerate(lines) if _STRONG.search(line)]


def key_error(lines: Sequence[str]) -> str:
    """The line that best says what went wrong, not merely that a step exited."""
    hits = _strong_lines(lines)
    specific = [
        i for i in hits if not (_EXIT_ONLY.search(lines[i]) or _NOT_A_HEADLINE.search(lines[i]))
    ]
    headline = [i for i in specific if _HEADLINE.search(lines[i])]
    chosen = headline or specific or hits
    if not chosen:
        return ""
    return lines[chosen[0]].replace("##[error]", "").strip()[:200]


def excerpt(lines: Sequence[str]) -> str:
    """Windows around the failure lines, within a fixed size, with omissions marked."""
    if not lines:
        return ""
    hits = _strong_lines(lines)
    keep: set[int] = set()

    def add(start: int, end: int) -> None:
        window = set(range(max(start, 0), min(end, len(lines))))
        if len(keep | window) <= MAX_LINES:
            keep.update(window)

    if not hits:
        add(len(lines) - MAX_LINES, len(lines))
    else:
        errors = [i for i in hits if "##[error]" in lines[i]]
        anchor = errors[-1] if errors else hits[-1]
        specific = [i for i in hits if not _EXIT_ONLY.search(lines[i])]
        # A bare exit code explains nothing, so then keep much more of what came before it.
        add(anchor - (30 if specific else MAX_LINES - 3), anchor + 3)
        for i in specific[:4] + specific[::-1]:
            add(i - 6, i + 10)

    out: list[str] = []
    previous = -1
    for i in sorted(keep):
        if i > previous + 1:
            out.append(f"[... {i - previous - 1} lines omitted ...]")
        line = lines[i]
        out.append(line if len(line) <= MAX_LINE_CHARS else line[:MAX_LINE_CHARS] + " [cut]")
        previous = i
    if previous < len(lines) - 1:
        out.append(f"[... {len(lines) - 1 - previous} lines omitted ...]")
    text = "\n".join(out)
    if len(text) > MAX_CHARS:
        half = MAX_CHARS // 2
        text = f"{text[:half]}\n[... cut ...]\n{text[-half:]}"
    return text
