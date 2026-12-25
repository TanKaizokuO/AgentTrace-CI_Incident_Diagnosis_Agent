"""The HTTP API. `python -m agenttrace.api`, run from the repo root.

There is no login, so it listens on this computer only and answers only to the names in
`AGENTTRACE_API_HOSTS`.
"""

import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from importlib.resources import files
from pathlib import Path
from typing import Any, Self

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agenttrace.dataset.schema import Candidate, read_jsonl
from agenttrace.incidents import CANDIDATES
from agenttrace.jobs import Job, Jobs, QueueFull, State
from agenttrace.runner import RECORDINGS, Options, run_triage
from agenttrace.settings import Settings

_NAME = r"[A-Za-z0-9_.-]{1,100}"
_ISSUE = re.compile(rf"https://github\.com/({_NAME}/{_NAME})/issues/(\d{{1,12}})")
_RUN = re.compile(rf"https://github\.com/({_NAME}/{_NAME})/actions/runs/(\d{{1,15}})")
_PAGE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
}

Runner = Callable[[Job], Awaitable[dict[str, Any]]]


def github_ref(url: str) -> str | None:
    """`owner/repo#1` or `owner/repo/runs/1`, or None if the address is anything else."""
    if match := _ISSUE.fullmatch(url):
        return f"{match[1]}#{match[2]}"
    if match := _RUN.fullmatch(url):
        return f"{match[1]}/runs/{match[2]}"
    return None


class TriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue_url: str | None = Field(
        default=None, max_length=300, description="A GitHub issue or Actions run"
    )
    incident: str | None = Field(default=None, max_length=100, description="A saved incident's id")

    @model_validator(mode="after")
    def check_one(self) -> Self:
        if (self.issue_url is None) == (self.incident is None):
            raise ValueError("give either issue_url or incident")
        return self


class Saved(BaseModel):
    id: str
    title: str
    source_url: str | None


class JobView(BaseModel):
    id: str
    incident: str
    state: State
    report: dict[str, Any] | None
    error: str


def view(job: Job) -> JobView:
    return JobView(
        id=job.id, incident=job.incident, state=job.state, report=job.report, error=job.error
    )


def saved_incidents(settings: Settings) -> dict[str, Saved]:
    """In replay mode only incidents with saved replies can be answered."""
    found = {}
    for index in CANDIDATES:
        for c in read_jsonl(index, Candidate):
            if settings.api_replay and not (RECORDINGS / settings.claude_model / c.id).is_dir():
                continue
            found[c.id] = Saved(id=c.id, title=c.title, source_url=c.source_url)
    return found


def _runner(settings: Settings) -> Runner:
    async def run(job: Job) -> dict[str, Any]:
        options = Options(live=job.live, cache=settings.api_cache, replay=settings.api_replay)
        return (await run_triage(job.incident, options, settings)).report()

    return run


def create_app(settings: Settings, run: Runner | None = None) -> FastAPI:
    saved = saved_incidents(settings)
    jobs = Jobs(run or _runner(settings), settings.api_queue)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        worker = asyncio.create_task(jobs.work())
        yield
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker

    app = FastAPI(title="AgentTrace", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.api_hosts)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "mode": "replay" if settings.api_replay else "model"}

    @app.get("/incidents")
    async def incidents() -> list[Saved]:
        return list(saved.values())

    @app.post("/triage", status_code=202)
    async def triage(body: TriageRequest, request: Request) -> JobView:
        # A web page can post plain text to this address without asking the browser, JSON it cannot.
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise HTTPException(415, "send application/json")
        if body.incident is not None:
            if body.incident not in saved:
                raise HTTPException(404, "no saved incident with this id")
            incident, live = body.incident, False
        else:
            ref = github_ref(body.issue_url or "")
            if ref is None:
                raise HTTPException(422, "issue_url must be a GitHub issue or Actions run address")
            if settings.api_replay:
                raise HTTPException(409, "this server only replays saved incidents")
            incident, live = ref, True
        try:
            return view(jobs.add(incident, live))
        except QueueFull:
            raise HTTPException(503, "too many waiting jobs", {"Retry-After": "60"}) from None

    @app.get("/triage/{job_id}")
    async def result(job_id: str) -> JobView:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "no such job")
        return view(job)

    for path, name, kind in (
        ("/", "index.html", "text/html"),
        ("/page.js", "page.js", "text/javascript"),
        ("/page.css", "page.css", "text/css"),
    ):
        app.get(path, include_in_schema=False)(_static(name, kind))
    return app


def _static(name: str, kind: str) -> Callable[[], Awaitable[Response]]:
    text = (files("agenttrace") / "page" / name).read_text(encoding="utf-8")

    async def serve() -> Response:
        return Response(text, headers=_PAGE_HEADERS, media_type=kind)

    return serve


def main() -> None:
    settings = Settings()
    if not Path("evals").is_dir():
        raise SystemExit("run this from the repo root")
    uvicorn.run(create_app(settings), host=settings.api_bind, port=settings.api_port)


if __name__ == "__main__":
    main()
