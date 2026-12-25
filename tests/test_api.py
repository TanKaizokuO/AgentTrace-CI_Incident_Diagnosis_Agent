import asyncio
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agenttrace.api import create_app, github_ref
from agenttrace.jobs import Job, Jobs, QueueFull
from agenttrace.settings import Settings

SAVED = "uv-run-50709429606"


async def echo(job: Job) -> dict[str, Any]:
    if job.incident == "o/r#13":
        raise RuntimeError("secret path /home/someone")
    if job.incident == "o/r#14":
        raise ValueError("set GH_TOKEN")
    return {"incident": job.incident, "live": job.live}


def client_for(**settings: Any) -> TestClient:
    app = create_app(Settings(_env_file=None, **settings), echo)
    return TestClient(app, base_url="http://localhost")


@pytest.fixture
def client() -> Iterator[TestClient]:
    with client_for() as client:
        yield client


def finished(client: TestClient, job: dict[str, Any], seconds: float = 20) -> dict[str, Any]:
    end = time.monotonic() + seconds
    while job["state"] in ("queued", "running") and time.monotonic() < end:
        time.sleep(0.02)
        job = client.get(f"/triage/{job['id']}").json()
    return job


@pytest.mark.parametrize(
    ("url", "ref"),
    [
        ("https://github.com/astral-sh/uv/issues/18890", "astral-sh/uv#18890"),
        (
            "https://github.com/astral-sh/uv/actions/runs/50709429606",
            "astral-sh/uv/runs/50709429606",
        ),
        ("https://github.com/astral-sh/uv/pull/1", None),
        ("https://github.com/astral-sh/uv/issues/1?x=1", None),
        ("https://github.com/astral-sh/uv/issues/1\n", None),
        ("https://github.com/a/b/c/issues/1", None),
        ("http://github.com/a/b/issues/1", None),
        ("https://github.com.example.org/a/b/issues/1", None),
        ("https://github.com@169.254.169.254/a/b/issues/1", None),
    ],
)
def test_reads_only_exact_github_addresses(url: str, ref: str | None) -> None:
    assert github_ref(url) == ref


def test_a_job_is_accepted_and_then_answered(client: TestClient) -> None:
    reply = client.post("/triage", json={"issue_url": "https://github.com/o/r/issues/1"})

    assert reply.status_code == 202
    assert finished(client, reply.json())["report"] == {"incident": "o/r#1", "live": True}


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({}, 422),
        ({"incident": SAVED, "issue_url": "https://github.com/o/r/issues/1"}, 422),
        ({"incident": SAVED, "budget": 1}, 422),
        ({"incident": "../../etc/passwd"}, 404),
        ({"issue_url": "https://example.org/"}, 422),
    ],
)
def test_refuses_other_requests(client: TestClient, body: dict[str, Any], status: int) -> None:
    assert client.post("/triage", json=body).status_code == status


def test_another_web_page_cannot_use_it(client: TestClient) -> None:
    text = client.post(
        "/triage", content=f'{{"incident": "{SAVED}"}}', headers={"Content-Type": "text/plain"}
    )
    renamed = client.get("/incidents", headers={"Host": "evil.example"})

    assert text.status_code in (415, 422)
    assert renamed.status_code == 400
    assert "access-control-allow-origin" not in client.get("/health").headers


def test_a_failed_job_does_not_stop_the_next_and_hides_details(client: TestClient) -> None:
    url = "https://github.com/o/r/issues/"
    crash, known, good = (
        finished(client, client.post("/triage", json={"issue_url": f"{url}{n}"}).json())
        for n in (13, 14, 15)
    )

    assert (crash["state"], crash["error"]) == ("failed", "internal error, see the server log")
    assert (known["state"], known["error"]) == ("failed", "set GH_TOKEN")
    assert good["state"] == "done"


def test_unknown_job(client: TestClient) -> None:
    assert client.get("/triage/nope").status_code == 404


def test_replay_mode_answers_a_saved_incident_without_a_model() -> None:
    app = create_app(Settings(_env_file=None, api_replay=True))
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/health").json() == {"status": "ok", "mode": "replay"}
        assert SAVED in [i["id"] for i in client.get("/incidents").json()]
        live = client.post("/triage", json={"issue_url": "https://github.com/o/r/issues/1"})
        job = finished(client, client.post("/triage", json={"incident": SAVED}).json())

    assert live.status_code == 409
    assert job["state"] == "done"
    assert job["report"]["status"] == "complete"
    assert job["report"]["diagnosis"]["evidence"]


def test_the_page_runs_only_its_own_script(client: TestClient) -> None:
    page = client.get("/")

    assert page.headers["content-type"].startswith("text/html")
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/page.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/page.css").status_code == 200
    # Logs and model text must never become HTML.
    assert "innerHTML" not in client.get("/page.js").text


def test_the_queue_has_an_end_and_does_not_repeat_open_jobs() -> None:
    async def go() -> None:
        jobs = Jobs(echo, waiting=1, kept=2)
        first = jobs.add("a", live=False)
        assert jobs.add("a", live=False) is first
        with pytest.raises(QueueFull):
            jobs.add("b", live=False)

        worker = asyncio.create_task(jobs.work())
        await jobs._queue.join()
        last = first
        for name in ("b", "c", "d"):
            last, first = first, jobs.add(name, live=False)
            await jobs._queue.join()
        worker.cancel()

        # Only the newest two are kept.
        assert [j.id for j in jobs._jobs.values()] == [last.id, first.id]
        assert first.state == "done"

    asyncio.run(asyncio.wait_for(go(), 5))
