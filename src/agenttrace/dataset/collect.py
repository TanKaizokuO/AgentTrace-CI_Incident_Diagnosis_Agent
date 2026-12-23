"""Collect candidate incidents: failed CI runs and public issues.

Rerunning keeps everything already saved (Actions logs expire, so saved copies are never
deleted or refetched) and only fetches what is needed to reach the targets.
"""

import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from agenttrace.dataset.github import GitHubError, RateLimitError, Reader
from agenttrace.dataset.sanitize import sanitize
from agenttrace.dataset.schema import Candidate, Source, read_jsonl, write_jsonl
from agenttrace.dataset.trim import excerpt, key_error, strip_timestamps

CANDIDATES = Path("evals/candidates/candidates.jsonl")
LOG_DIR = Path("evals/candidates/logs")
ISSUE_DIR = Path("evals/candidates/issues")

JOBS_PER_RUN = 2
MAX_BODY_CHARS = 5000
MAX_COMMENT_CHARS = 1500
# Jobs that only report that some other job failed.
_AGGREGATE_JOB = re.compile(r"(?i)all (?:required )?(?:jobs|checks)|checks? passed|required.*pass")


def _names(*values: Any) -> set[str]:
    """Every login and author name found in the user objects of an API payload."""
    found: set[str] = set()
    for value in values:
        if isinstance(value, dict):
            found.update(str(value[k]) for k in ("login", "name") if value.get(k))
    return found


def _run_names(run: dict[str, Any]) -> set[str]:
    commit = run.get("head_commit") or {}
    head = run.get("head_repository") or {}
    return _names(
        run.get("actor"),
        run.get("triggering_actor"),
        commit.get("author"),
        commit.get("committer"),
        head.get("owner"),
    )


@dataclass
class RunLog:
    """One failed run, fetched and sanitised but not yet saved."""

    candidate: Candidate
    text: str
    group: str
    signature: str


def classify(job: str, step: str, text: str) -> str:
    """A rough bucket, used only to pick a varied set. It is not a label."""
    named = f"{job} {step}".lower()
    rules = (
        (
            "lint_type",
            r"lint|mypy|pyright|typ(?:e|ing)|clippy|\bfmt\b|format|pre-commit|docstring|"
            r"code.?check|zizmor",
        ),
        ("build", r"wheel|build binary|compile|cross|docker|\bmsrv\b"),
        ("docs", r"\bdocs?\b"),
    )
    infra = (
        r"(?i)timed out|ETIMEDOUT|ECONNRESET|No space left|shutdown signal|HTTP (?:429|50\d)|"
        r"50[234] (?:Bad|Service|Gateway)|rate limit|lost communication"
    )
    dependency = (
        r"(?i)No solution found|ResolutionImpossible|Could not find a version|ERR_PNPM|"
        r"ModuleNotFoundError|ImportError|unresolved import|lock ?file|ERESOLVE"
    )
    if re.search(infra, text):
        return "timeout_infra"
    if re.search(dependency, text):
        return "dependency"
    for bucket, pattern in rules:
        if re.search(pattern, named):
            return bucket
    if re.search(r"error\[E\d+\]|could not compile|ninja: build stopped", text):
        return "build"
    return "test"


class Collector:
    def __init__(self, reader: Reader, root: Path, today: date, workers: int = 4) -> None:
        self.reader = reader
        self.root = root
        self.today = today
        self.workers = workers
        self.candidates = {c.id: c for c in read_jsonl(root / CANDIDATES, Candidate)}
        self.problems: list[str] = []

    def _save(self, candidate: Candidate, text: str) -> None:
        path = self.root / candidate.artifacts[0]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.candidates[candidate.id] = candidate
        write_jsonl(self.root / CANDIDATES, list(self.candidates.values()))

    def _count(self, source: Source, kind: str, *, rerun: bool | None = None) -> int:
        return sum(
            1
            for c in self.candidates.values()
            if c.repo == source.repo
            and c.kind == kind
            and (rerun is None or ((c.run_attempt or 1) > 1) == rerun)
        )

    def fetch_run(
        self, source: Source, run: dict[str, Any], attempt: int | None = None
    ) -> RunLog | None:
        """Fetch the failed jobs of a run, or of an earlier attempt that a rerun replaced."""
        base = f"repos/{source.repo}"
        run_id = int(run["id"])
        path = f"{base}/actions/runs/{run_id}"
        if attempt is not None:
            path += f"/attempts/{attempt}"
        jobs = self.reader.get_json(f"{path}/jobs", {"per_page": "100"})["jobs"]
        failed = [
            j
            for j in jobs
            if j["conclusion"] in ("failure", "timed_out") and not _AGGREGATE_JOB.search(j["name"])
        ]
        if not failed:
            return None
        names = _run_names(run)
        sections: list[str] = []
        job_ids: list[int] = []
        first_error = step_name = ""
        for job in failed[:JOBS_PER_RUN]:
            try:
                lines = strip_timestamps(
                    self.reader.get_text(f"{base}/actions/jobs/{job['id']}/logs")
                )
            except RateLimitError:
                raise
            except GitHubError as error:
                self.problems.append(str(error))
                continue
            step = next(
                (s["name"] for s in job.get("steps", []) if s.get("conclusion") == "failure"), ""
            )
            step_name = step_name or step
            first_error = first_error or key_error(lines)
            job_ids.append(int(job["id"]))
            sections.append(f"=== job: {job['name']} | failed step: {step} ===\n{excerpt(lines)}")
        if not sections:
            return None
        text = sanitize("\n\n".join(sections), names) + "\n"
        first_error = sanitize(first_error, names)
        short = source.repo.split("/")[1]
        candidate = Candidate(
            id=f"{short}-run-{run_id}",
            kind="ci_run",
            repo=source.repo,
            licence=source.licence,
            source_url=f"https://github.com/{source.repo}/actions/runs/{run_id}"
            + (f"/attempts/{attempt}" if attempt is not None else ""),
            run_id=run_id,
            run_attempt=run.get("run_attempt", 1),
            job_ids=job_ids,
            commit_sha=run["head_sha"],
            title=sanitize(f"{run['name']}: {failed[0]['name']}", names),
            fetched_on=self.today,
            artifacts=[(LOG_DIR / f"{short}-run-{run_id}.log").as_posix()],
            key_error=first_error,
        )
        group = classify(failed[0]["name"], step_name, text)
        signature = re.sub(r"\d+", "N", first_error) or failed[0]["name"]
        return RunLog(candidate, text, group, signature)

    def _try_fetch(
        self, source: Source, run: dict[str, Any], attempt: int | None = None
    ) -> RunLog | None:
        try:
            return self.fetch_run(source, run, attempt)
        except RateLimitError:
            raise
        except GitHubError as error:
            self.problems.append(str(error))
            return None

    def _list_runs(self, source: Source, status: str, pages: int) -> list[dict[str, Any]]:
        runs: list[dict[str, Any]] = []
        for page in range(1, pages + 1):
            batch = self.reader.get_json(
                f"repos/{source.repo}/actions/runs",
                {"status": status, "per_page": "100", "page": str(page)},
            )["workflow_runs"]
            runs += [r for r in batch if r["name"] not in source.skip_workflows]
            if len(batch) < 100:
                break
        return runs

    def collect_runs(self, source: Source) -> None:
        for run_id in source.pinned_runs:
            if f"{source.repo.split('/')[1]}-run-{run_id}" in self.candidates:
                continue
            run = self._pinned(f"repos/{source.repo}/actions/runs/{run_id}")
            log = self._try_fetch(source, run) if run else None
            if log:
                self._save(log.candidate, log.text)

        wanted = source.ci_runs - self._count(source, "ci_run", rerun=False)
        if wanted <= 0:
            return
        seen_commits = {c.commit_sha for c in self.candidates.values()}
        pool: list[dict[str, Any]] = []
        for run in self._list_runs(source, "failure", pages=4):
            if run["head_sha"] not in seen_commits and run.get("run_attempt", 1) == 1:
                seen_commits.add(run["head_sha"])
                pool.append(run)
        # Spread the sample over the whole window instead of taking one busy afternoon.
        sample = pool[:: max(1, len(pool) // (wanted * 4))][: wanted * 4]
        with ThreadPoolExecutor(self.workers) as executor:
            logs = [
                log for log in executor.map(lambda r: self._try_fetch(source, r), sample) if log
            ]
        for log in pick_varied(logs, wanted):
            self._save(log.candidate, log.text)

    def collect_flaky(self, source: Source) -> None:
        """Failures that passed when the same commit was rerun."""
        wanted = source.flaky_runs - self._count(source, "ci_run", rerun=True)
        if wanted <= 0:
            return
        rerun = [
            r for r in self._list_runs(source, "success", pages=6) if r.get("run_attempt", 1) > 1
        ]
        for run in rerun:
            if wanted == 0:
                break
            if f"{source.repo.split('/')[1]}-run-{run['id']}" in self.candidates:
                continue
            log = self._try_fetch(source, run, attempt=1)
            if log:
                self._save(log.candidate, log.text)
                wanted -= 1

    def _pinned(self, path: str) -> dict[str, Any] | None:
        try:
            result: dict[str, Any] = self.reader.get_json(path)
        except RateLimitError:
            raise
        except GitHubError as error:
            self.problems.append(str(error))
            return None
        return result

    def save_issue(self, source: Source, number: int) -> bool:
        short = source.repo.split("/")[1]
        identifier = f"{short}-issue-{number}"
        if identifier in self.candidates:
            return False
        base = f"repos/{source.repo}/issues/{number}"
        issue = self._pinned(base)
        if issue is None or "pull_request" in issue:
            return False
        comments = self.reader.get_json(f"{base}/comments", {"per_page": "100"})
        comments = [c for c in comments if (c.get("user") or {}).get("type") != "Bot"]
        names = _names(issue.get("user"), *[c.get("user") for c in comments])
        shown = comments if len(comments) <= 8 else comments[:5] + comments[-3:]

        def clean(value: str | None, limit: int) -> str:
            text = sanitize(value or "", names, prose=True).strip()
            return text if len(text) <= limit else text[:limit] + "\n[... cut ...]"

        title = clean(issue["title"], 200)
        parts = [
            f"# {title}",
            f"State: {issue['state']}. Comments shown: {len(shown)} of {len(comments)}.",
            "## Body",
            clean(issue.get("body"), MAX_BODY_CHARS),
        ]
        for index, comment in enumerate(shown, start=1):
            role = str(comment.get("author_association", "NONE")).lower()
            parts += [
                f"## Comment {index} ({role})",
                clean(comment.get("body"), MAX_COMMENT_CHARS),
            ]
        candidate = Candidate(
            id=identifier,
            kind="issue",
            repo=source.repo,
            licence=source.licence,
            source_url=f"https://github.com/{source.repo}/issues/{number}",
            issue_number=number,
            title=title,
            fetched_on=self.today,
            artifacts=[(ISSUE_DIR / f"{identifier}.md").as_posix()],
        )
        self._save(candidate, "\n\n".join(parts) + "\n")
        return True

    def collect_issues(self, source: Source) -> None:
        for number in source.pinned_issues:
            self.save_issue(source, number)
        # Take from each search in turn so one query does not fill the whole quota.
        results: list[list[int]] = []
        if self._count(source, "issue") < source.issues:
            for query in source.issue_searches:
                found = self.reader.get_json(
                    "search/issues",
                    {"q": f"repo:{source.repo} is:issue is:closed {query}", "per_page": "20"},
                )["items"]
                results.append([int(i["number"]) for i in found if i.get("comments", 0) >= 1])
        for index in range(max((len(r) for r in results), default=0)):
            for numbers in results:
                if self._count(source, "issue") >= source.issues:
                    return
                if index < len(numbers):
                    self.save_issue(source, numbers[index])

    def collect(self, sources: list[Source]) -> Counter[str]:
        # Logs first, for every source: they are the only thing that expires.
        for source in sources:
            self.collect_runs(source)
            self.collect_flaky(source)
        for source in sources:
            self.collect_issues(source)
        return Counter(f"{c.repo} {c.kind}" for c in self.candidates.values())


def pick_varied(logs: list[RunLog], wanted: int) -> list[RunLog]:
    """Take turns between failure buckets, skipping repeats of the same error."""
    buckets: dict[str, list[RunLog]] = {}
    seen: set[str] = set()
    for log in logs:
        if log.signature not in seen:
            seen.add(log.signature)
            buckets.setdefault(log.group, []).append(log)
    picked: list[RunLog] = []
    while len(picked) < wanted and any(buckets.values()):
        for group in sorted(buckets):
            if buckets[group] and len(picked) < wanted:
                picked.append(buckets[group].pop(0))
    return picked
