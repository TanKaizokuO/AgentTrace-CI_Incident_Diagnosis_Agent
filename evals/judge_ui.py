"""A local page for judging whether a proposed cause matches the expected one. Run from anywhere:

    uv run python evals/judge_ui.py             # then open http://127.0.0.1:8766

Your answers go into the `human_match` column of `evals/calibration.csv` (y, n, or u for not
sure), which `calibrate` reads. The page is never given the model judge's verdict or any score.
"""

import argparse
import csv
import hashlib
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from review_ui import ROOT, page_server, read_excerpt

from agenttrace.dataset import golden
from agenttrace.evals.calibrate import CALIBRATION, COLUMNS, UNSURE

PAGE = Path(__file__).with_name("judge_ui.html")
ANSWERS = ("y", "n", UNSURE, "")
NOTE = "note"
MAX_NOTE = 1_000
_FORMULA = ("=", "+", "-", "@")


def _shown(cell: str) -> str:
    """Without the quote that keeps a spreadsheet from running the cell."""
    return cell[1:] if cell.startswith("'") and cell[1:].startswith(_FORMULA) else cell


def read_pairs(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not path.exists():
        raise ValueError(
            f"{path} does not exist; make it with "
            "`uv run python -m agenttrace.evals sheet --out evals/results/record`"
        )
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        columns = list(reader.fieldnames or ())
        if not set(COLUMNS) <= set(columns):
            raise ValueError(f"{path} needs the columns {', '.join(COLUMNS)}")
        return columns, [{name: record[name] or "" for name in columns} for record in reader]


def _order(record: dict[str, str]) -> str:
    """Shuffled, and the same every time."""
    return hashlib.sha256(f"agenttrace-judge-3:{record['id']}".encode()).hexdigest()


def rows_for_page(root: Path, path: Path) -> list[dict[str, str]]:
    """Only what a person may see: each field is named here, so nothing else can slip in."""
    cases = golden.read_sheet(root)
    rows = []
    for record in sorted(read_pairs(path)[1], key=_order):
        case = cases.get(record["id"], {})
        rows.append(
            {
                "id": record["id"],
                "title": _shown(case.get("title", "")) or record["id"],
                "source_url": case.get("source_url", ""),
                "expected": _shown(record["expected_cause"]),
                "proposed": _shown(record["proposed_cause"]),
                "answer": record["human_match"].strip().lower(),
                "note": _shown(record.get(NOTE, "")),
            }
        )
    return rows


def save_answer(path: Path, data: dict) -> dict[str, str]:
    """Sets the answer, the note or both on one row, and replaces the file in one step."""
    columns, records = read_pairs(path)
    record = next((r for r in records if r["id"] == data.get("id")), None)
    if record is None:
        raise ValueError("no such row")
    if "answer" in data:
        if data["answer"] not in ANSWERS:
            raise ValueError("unknown answer")
        record["human_match"] = data["answer"]
    if NOTE in data:
        note = " ".join(str(data[NOTE]).split())[:MAX_NOTE]
        record[NOTE] = f"'{note}" if note.startswith(_FORMULA) else note
    if NOTE not in columns:
        columns.append(NOTE)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, columns, restval="")
        writer.writeheader()
        writer.writerows(records)
    temporary.replace(path)
    return {"answer": record["human_match"], "note": _shown(record.get(NOTE, ""))}


def make_server(root: Path, path: Path, port: int) -> ThreadingHTTPServer:
    lock = threading.Lock()  # Two saves at once would lose one.

    def get(url: str) -> object:
        if url == "/rows":
            return {"rows": rows_for_page(root, path)}
        if url.startswith("/excerpt/"):
            return {"text": read_excerpt(root, url.removeprefix("/excerpt/"))}
        return None

    def post(data: dict) -> object:
        with lock:
            return save_answer(path, data)

    return page_server(PAGE, get, post, port)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--csv", type=Path, default=ROOT / CALIBRATION, help="the pairs")
    args = parser.parse_args(argv)
    path = args.csv.resolve()
    try:
        read_pairs(path)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    server = make_server(ROOT, path, args.port)
    print(f"Cause check: http://127.0.0.1:{server.server_address[1]}  (Ctrl+C to stop)")
    print(f"Answers are saved to {path}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
