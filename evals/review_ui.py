"""A local page for checking the golden labels by eye. Run from anywhere:

    uv run python evals/review_ui.py            # then open http://127.0.0.1:8765

Your verdicts go to `evals/label_review.json`. The sheet and the golden file are never written,
because `build` records every label as Claude's.
"""

import argparse
import json
import re
import secrets
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agenttrace.dataset import golden
from agenttrace.dataset.schema import FAILURE_TYPES

ROOT = Path(__file__).resolve().parent.parent
PAGE = Path(__file__).with_name("review_ui.html")
GUIDE = Path("evals/LABELLING.md")
REVIEW = Path("evals/label_review.json")
VERDICTS = ("agree", "change", "unsure")
MAX_BODY = 20_000


def read_doubts(root: Path, ids: set[str]) -> dict[str, str]:
    """The rows the labeller is least sure of, from the table in the guide."""
    doubts: dict[str, str] = {}
    text = (root / GUIDE).read_text(encoding="utf-8")
    section = text.partition("## Rows to check first")[2].partition("\n## ")[0]
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 3:
            continue
        for identifier in re.findall(r"`([a-z0-9-]+)`", line):
            if identifier in ids:
                doubts[identifier] = cells[2].replace("`", "")
    return doubts


def read_reviews(path: Path) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def label_of(row: dict[str, str]) -> dict[str, str]:
    return {column: row[column] for column in golden.LABEL_COLUMNS}


def rows_for_page(root: Path, review_path: Path) -> list[dict]:
    sheet = golden.read_sheet(root)
    doubts = read_doubts(root, set(sheet))
    reviews = read_reviews(review_path)
    rows = []
    for identifier, row in sheet.items():
        review = reviews.get(identifier)
        rows.append(
            {
                **row,
                "doubt": doubts.get(identifier, ""),
                "review": review,
                # The label moved after it was checked, so the verdict no longer covers it.
                "stale": bool(review) and review["checked_label"] != label_of(row),
            }
        )
    return rows


def check_correction(label: dict[str, str]) -> None:
    """The rules `build` applies, so that a correction can be taken over as it is."""
    if len(label["expected_cause"]) < 10:
        raise ValueError("the cause needs at least 10 characters")
    refuse = golden._parse_refuse(label["refuse"])
    tools = golden._parse_tools(label["expected_tools"])
    if not refuse and not tools:
        raise ValueError("a case that is not refused needs at least one tool")
    if label["failure_type"] and label["failure_type"] not in FAILURE_TYPES:
        raise ValueError(f"failure type must be one of {', '.join(FAILURE_TYPES)}")


def save_review(root: Path, review_path: Path, data: dict) -> dict | None:
    sheet = golden.read_sheet(root)
    identifier = data.get("id")
    if identifier not in sheet:
        raise ValueError("no such row")
    reviews = read_reviews(review_path)
    verdict = data.get("verdict")
    if verdict is None:
        reviews.pop(identifier, None)
        entry = None
    else:
        if verdict not in VERDICTS:
            raise ValueError("unknown verdict")
        checked = label_of(sheet[identifier])
        if verdict == "agree" and not checked["expected_cause"]:
            raise ValueError("this row has no label to agree with")
        entry = {
            "verdict": verdict,
            "checked_label": checked,
            "comment": str(data.get("comment", "")).strip(),
            "reviewed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        if verdict == "change":
            given = data.get("label") or {}
            label = {c: str(given.get(c, "")).strip() for c in golden.LABEL_COLUMNS}
            check_correction(label)
            entry["label"] = label
        reviews[identifier] = entry
    temporary = review_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(reviews, indent=2, ensure_ascii=False) + "\n", "utf-8")
    temporary.replace(review_path)
    return entry


def read_excerpt(root: Path, identifier: str) -> str:
    row = golden.read_sheet(root).get(identifier)
    if row is None:
        raise ValueError("no such row")
    path = (root / row["read_this"]).resolve()
    if not path.is_relative_to((root / "evals/candidates").resolve()):
        raise ValueError("the excerpt is outside evals/candidates")
    return path.read_text(encoding="utf-8", errors="replace")


def page_server(
    page_path: Path,
    get: Callable[[str], object],
    post: Callable[[dict], object],
    port: int,
) -> ThreadingHTTPServer:
    """One page on 127.0.0.1. `get` answers a path with data, or None; `post` takes /review."""
    token = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            pass

        def reply(self, status: HTTPStatus, body: str, kind: str, nonce: str = "") -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; connect-src 'self'; "
                f"script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'",
            )
            self.end_headers()
            self.wfile.write(payload)

        def send_json(self, data: object, status: HTTPStatus = HTTPStatus.OK) -> None:
            self.reply(status, json.dumps(data), "application/json")

        def local_host(self) -> bool:
            """Refuse other host names, so that a web page cannot reach this server by DNS."""
            port_now = self.server.server_address[1]
            return self.headers.get("Host") in {f"127.0.0.1:{port_now}", f"localhost:{port_now}"}

        def do_GET(self) -> None:
            if not self.local_host():
                self.send_json({"error": "wrong host"}, HTTPStatus.FORBIDDEN)
                return
            try:
                if self.path == "/":
                    nonce = secrets.token_urlsafe(16)
                    page = page_path.read_text(encoding="utf-8")
                    page = page.replace("__NONCE__", nonce).replace("__TOKEN__", token)
                    self.reply(HTTPStatus.OK, page, "text/html", nonce)
                elif (data := get(self.path)) is not None:
                    self.send_json(data)
                else:
                    self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            except (OSError, ValueError) as error:
                self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:
            sent = self.headers.get("X-Review-Token", "")
            if not (self.local_host() and secrets.compare_digest(sent.encode(), token.encode())):
                self.send_json({"error": "reload the page"}, HTTPStatus.FORBIDDEN)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.path != "/review" or not 0 < length <= MAX_BODY:
                    raise ValueError("bad request")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("bad request")
                self.send_json(post(data))
            except (OSError, ValueError, TypeError, AttributeError) as error:
                self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def make_server(root: Path, review_path: Path, port: int) -> ThreadingHTTPServer:
    def get(path: str) -> object:
        if path == "/rows":
            return {
                "rows": rows_for_page(root, review_path),
                "failure_types": FAILURE_TYPES,
                "tools": list(golden.TOOL_ALIASES),
            }
        if path.startswith("/excerpt/"):
            return {"text": read_excerpt(root, path.removeprefix("/excerpt/"))}
        return None

    def post(data: dict) -> object:
        return {"review": save_review(root, review_path, data)}

    return page_server(PAGE, get, post, port)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out", type=Path, default=ROOT / REVIEW, help="where verdicts go")
    args = parser.parse_args(argv)
    server = make_server(ROOT, args.out.resolve(), args.port)
    print(f"Label check: http://127.0.0.1:{server.server_address[1]}  (Ctrl+C to stop)")
    print(f"Verdicts are saved to {args.out.resolve()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
