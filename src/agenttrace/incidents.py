"""Where the GitHub tools read from: saved candidates (offline) or the GitHub API (read-only)."""

import hashlib
import re
from pathlib import Path
from typing import Protocol

from agenttrace.dataset.github import Reader
from agenttrace.dataset.sanitize import sanitize
from agenttrace.dataset.schema import Candidate, read_jsonl
from agenttrace.dataset.trim import excerpt, strip_timestamps

CANDIDATES = (
    Path("evals/candidates/candidates.jsonl"),
    Path("evals/candidates/synthetic.jsonl"),
)
MAX_CHARS = 14_000
MAX_COMMENTS = 20
_COMMENTS = re.compile(r"(?m)^## Comment 1\b")
_LIVE_ISSUE = re.compile(r"^([\w.-]+/[\w.-]+)#(\d+)$")
_LIVE_RUN = re.compile(r"^([\w.-]+/[\w.-]+)/runs/(\d+)$")


class IncidentError(Exception):
    """The incident has no such document, or the reference is not valid."""


class IncidentSource(Protocol):
    def issue(self, ref: str) -> str: ...

    def comments(self, ref: str) -> str: ...

    def ci_log(self, ref: str) -> str: ...


def opaque_ref(identifier: str) -> str:
    """A name for a saved incident. The dataset ids say which cases are traps."""
    return "incident-" + hashlib.sha256(identifier.encode()).hexdigest()[:12]


def _cut(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    half = MAX_CHARS // 2
    return f"{text[:half]}\n[... {len(text) - 2 * half} characters omitted ...]\n{text[-half:]}"


class RecordedIncidents:
    """Serves the artifacts saved in `evals/candidates`. It never reads the labels."""

    def __init__(self, root: Path) -> None:
        self._artifacts: dict[str, list[Path]] = {}
        allowed = (root / "evals/candidates").resolve()
        for index in CANDIDATES:
            for candidate in read_jsonl(root / index, Candidate):
                paths = [(root / a).resolve() for a in candidate.artifacts]
                if not all(p.is_relative_to(allowed) for p in paths):
                    raise IncidentError(f"{candidate.id}: artifact outside evals/candidates")
                self._artifacts[opaque_ref(candidate.id)] = paths

    def _read(self, ref: str, suffix: str) -> str | None:
        if ref not in self._artifacts:
            raise IncidentError("unknown incident reference")
        texts = [p.read_text(encoding="utf-8") for p in self._artifacts[ref] if p.suffix == suffix]
        return "\n".join(texts) if texts else None

    def _issue_parts(self, ref: str) -> tuple[str, str]:
        text = self._read(ref, ".md")
        if text is None:
            raise IncidentError("this incident has no issue")
        match = _COMMENTS.search(text)
        return (text, "") if match is None else (text[: match.start()], text[match.start() :])

    def issue(self, ref: str) -> str:
        return _cut(self._issue_parts(ref)[0].strip())

    def comments(self, ref: str) -> str:
        return _cut(self._issue_parts(ref)[1].strip() or "This issue has no comments.")

    def ci_log(self, ref: str) -> str:
        text = self._read(ref, ".log")
        if text is None:
            raise IncidentError("this incident has no CI log")
        return _cut(text)


class LiveIncidents:
    """Reads `owner/repo#123` and `owner/repo/runs/456` with GET requests only."""

    def __init__(self, reader: Reader) -> None:
        self._reader = reader

    @staticmethod
    def _match(pattern: re.Pattern[str], ref: str, what: str) -> tuple[str, str]:
        match = pattern.match(ref)
        if match is None:
            raise IncidentError(f"this incident has no {what}")
        return match[1], match[2]

    def issue(self, ref: str) -> str:
        repo, number = self._match(_LIVE_ISSUE, ref, "issue")
        data = self._reader.get_json(f"repos/{repo}/issues/{number}")
        body = data.get("body") or ""
        text = f"# {data['title']}\n\nState: {data['state']}.\n\n## Body\n\n{body}"
        return _cut(sanitize(text, prose=True))

    def comments(self, ref: str) -> str:
        repo, number = self._match(_LIVE_ISSUE, ref, "issue")
        data = self._reader.get_json(
            f"repos/{repo}/issues/{number}/comments", {"per_page": str(MAX_COMMENTS)}
        )
        parts = [
            f"## Comment {i} ({str(c.get('author_association', 'none')).lower()})\n\n{c['body']}"
            for i, c in enumerate(data, start=1)
        ]
        return _cut(sanitize("\n\n".join(parts), prose=True) or "This issue has no comments.")

    def ci_log(self, ref: str) -> str:
        repo, run = self._match(_LIVE_RUN, ref, "CI run")
        data = self._reader.get_json(
            f"repos/{repo}/actions/runs/{run}/jobs", {"filter": "latest", "per_page": "100"}
        )
        failed = [j for j in data["jobs"] if j.get("conclusion") in ("failure", "timed_out")]
        if not failed:
            return "No job of this run failed."
        parts = []
        for job in failed[:2]:
            log = self._reader.get_text(f"repos/{repo}/actions/jobs/{job['id']}/logs")
            lines = strip_timestamps(log)
            parts.append(f"=== job: {job['name']} ===\n{excerpt(lines)}")
        return _cut(sanitize("\n\n".join(parts)))
