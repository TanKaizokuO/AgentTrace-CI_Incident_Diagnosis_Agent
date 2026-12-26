"""The two local pages in `evals/`: the cause check, and the label check it shares a server with."""

import csv
import importlib
import re
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from agenttrace.evals import __main__ as cli
from agenttrace.evals.calibrate import COLUMNS, read_sheet, read_verdicts
from agenttrace.fake import FakeProvider

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "evals"))
judge_ui = importlib.import_module("judge_ui")
review_ui = importlib.import_module("review_ui")

IDS = ["uv-run-49673080849", "uv-run-51233454698", "uv-issue-1491", "vite-issue-13672"]


def sheet(path: Path, marks: tuple[str, ...] = ("", "", "", "")) -> Path:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        for identifier, mark in zip(IDS, marks, strict=True):
            writer.writerow([identifier, "'--frozen is missing", "<b>proposed</b>\nline two", mark])
    return path


@contextmanager
def serving(server: ThreadingHTTPServer) -> Iterator[httpx.Client]:
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        with httpx.Client(base_url=url, trust_env=False) as client:
            yield client
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def token_of(client: httpx.Client) -> dict[str, str]:
    found = re.search(r'const TOKEN = "([^"]+)"', client.get("/").text)
    assert found
    return {"X-Review-Token": found[1]}


def test_only_yes_and_no_are_verdicts(tmp_path: Path) -> None:
    path = sheet(tmp_path / "c.csv", ("y", "u", "N", ""))

    verdicts = read_verdicts(path)

    assert [(r.id, r.human) for r in verdicts.rows] == [(IDS[0], True), (IDS[2], False)]
    assert (verdicts.unsure, verdicts.unanswered) == (1, 1)
    assert read_sheet(path) == verdicts.rows
    with pytest.raises(ValueError, match="1 not sure, 3 unanswered"):
        read_sheet(sheet(path, ("u", "", "", "")))
    with pytest.raises(ValueError, match="must be y, n or u"):
        read_sheet(sheet(path, ("yes", "", "", "")))


def test_calibrate_says_how_many_rows_it_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = sheet(tmp_path / "c.csv", ("y", "n", "u", ""))
    replies = iter([True, False])

    def providers(*_: object) -> Callable[[str], FakeProvider]:
        return lambda _: FakeProvider([{"match": next(replies), "reason": "r"}])

    monkeypatch.setattr(cli, "providers", providers)

    assert cli.main(["calibrate", "--replay", "--csv", str(path)]) == 0
    out = capsys.readouterr().out
    assert "2 rows judged, 2 not judged (1 not sure, 1 unanswered)" in out
    assert "Raw agreement 100.0%" in out


def test_the_cause_page_gets_the_pair_and_nothing_about_the_judge(tmp_path: Path) -> None:
    path = sheet(tmp_path / "c.csv")
    with serving(judge_ui.make_server(ROOT, path, 0)) as client:
        rows = client.get("/rows").json()["rows"]
        page = client.get("/").text
        excerpt = client.get(f"/excerpt/{IDS[0]}").json()["text"]

    assert sorted(r["id"] for r in rows) == sorted(IDS)
    assert [r["id"] for r in rows] != IDS  # shuffled
    assert rows == judge_ui.rows_for_page(ROOT, path)  # and the same every time
    for row in rows:
        assert set(row) == {"id", "title", "source_url", "expected", "proposed", "answer", "note"}
        assert row["expected"] == "--frozen is missing"  # without the spreadsheet's quote
        assert row["proposed"] == "<b>proposed</b>\nline two"
    for word in ("failure_type", "judge_reason", "passed"):
        assert word not in page
    assert excerpt
    assert "innerHTML" not in page


def test_answers_and_notes_are_saved_and_kept_after_a_restart(tmp_path: Path) -> None:
    path = sheet(tmp_path / "c.csv")
    labels = (ROOT / review_ui.REVIEW).read_bytes()
    with serving(judge_ui.make_server(ROOT, path, 0)) as client:
        token = token_of(client)

        def post(**data: str) -> httpx.Response:
            return client.post("/review", headers=token, json=data)

        assert post(id=IDS[0], answer="y").json() == {"answer": "y", "note": ""}
        assert post(id=IDS[0], note="=1+1").json() == {"answer": "y", "note": "=1+1"}
        assert post(id=IDS[1], answer="u", note="too vague").status_code == 200
        assert post(id=IDS[2], answer="n").status_code == 200
        assert post(id=IDS[2], answer="y").status_code == 200  # changed later
        assert post(id=IDS[3], answer="maybe").status_code == 400
        assert post(id="no-such-row", answer="y").status_code == 400

    stored = path.read_text(encoding="utf-8")
    assert "'=1+1" in stored  # a spreadsheet must not run a note
    assert "'--frozen is missing" in stored
    assert not path.with_suffix(".tmp").exists()
    assert [(r.id, r.human) for r in read_sheet(path)] == [(IDS[0], True), (IDS[2], True)]
    with serving(judge_ui.make_server(ROOT, path, 0)) as client:
        rows = {r["id"]: r for r in client.get("/rows").json()["rows"]}
    assert [rows[i]["answer"] for i in IDS] == ["y", "u", "y", ""]
    assert rows[IDS[1]]["note"] == "too vague"
    assert (ROOT / review_ui.REVIEW).read_bytes() == labels


def test_other_hosts_and_pages_cannot_write(tmp_path: Path) -> None:
    path = sheet(tmp_path / "c.csv")
    before = path.read_bytes()
    data = {"id": IDS[0], "answer": "y"}
    with serving(judge_ui.make_server(ROOT, path, 0)) as client:
        token = token_of(client)
        assert client.get("/rows", headers={"Host": "evil.example"}).status_code == 403
        assert client.post("/review", json=data).status_code == 403
        assert client.post("/review", json=data, headers={"X-Review-Token": "x"}).status_code == 403
        evil = {**token, "Host": "evil.example"}
        assert client.post("/review", json=data, headers=evil).status_code == 403
        assert client.get("/excerpt/../../.env").status_code != 200

    assert path.read_bytes() == before


def test_the_label_page_still_serves_and_saves(tmp_path: Path) -> None:
    review = tmp_path / "review.json"
    with serving(review_ui.make_server(ROOT, review, 0)) as client:
        token = token_of(client)
        body = client.get("/rows").json()
        assert set(body) == {"rows", "failure_types", "tools"}
        identifier = body["rows"][0]["id"]
        assert client.get(f"/excerpt/{identifier}").json()["text"]
        saved = client.post("/review", headers=token, json={"id": identifier, "verdict": "unsure"})
        assert saved.json()["review"]["verdict"] == "unsure"
        assert client.get("/nothing").status_code == 404

    assert identifier in review_ui.read_reviews(review)
