"""A small queue inside the process: one run at a time, results kept in memory."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import uuid4

log = logging.getLogger(__name__)

State = Literal["queued", "running", "done", "failed"]


@dataclass
class Job:
    id: str
    incident: str
    live: bool
    state: State = "queued"
    report: dict[str, Any] | None = None
    error: str = ""


class QueueFull(Exception):
    """The caller should try again later."""


class Jobs:
    """Jobs are lost when the process stops. That is accepted: a triage can be asked for again."""

    def __init__(
        self, run: Callable[[Job], Awaitable[dict[str, Any]]], waiting: int = 20, kept: int = 200
    ) -> None:
        self._run = run
        self._queue: asyncio.Queue[Job] = asyncio.Queue(waiting)
        self._jobs: dict[str, Job] = {}
        self._kept = kept

    def add(self, incident: str, live: bool) -> Job:
        """The same incident is not queued twice while its first job is still open."""
        for job in self._jobs.values():
            if (job.incident, job.live) == (incident, live) and job.state in ("queued", "running"):
                return job
        job = Job(uuid4().hex, incident, live)
        try:
            self._queue.put_nowait(job)
        except asyncio.QueueFull:
            raise QueueFull from None
        self._jobs[job.id] = job
        self._forget()
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def _forget(self) -> None:
        finished = [j.id for j in self._jobs.values() if j.state in ("done", "failed")]
        for job_id in finished[: max(0, len(self._jobs) - self._kept)]:
            del self._jobs[job_id]

    async def work(self) -> None:
        """Runs until it is cancelled. A failed job never stops it."""
        while True:
            job = await self._queue.get()
            job.state = "running"
            try:
                job.report = await self._run(job)
                job.state = "done"
            except ValueError as error:
                job.state, job.error = "failed", str(error)
            except Exception:
                log.exception("job %s failed", job.id)
                job.state, job.error = "failed", "internal error, see the server log"
            finally:
                self._queue.task_done()
