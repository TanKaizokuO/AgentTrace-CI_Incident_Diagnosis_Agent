"""`python -m agenttrace <incident>`, run from the repo root. Prints the result as JSON."""

import argparse
import asyncio
import json
import sys

from agenttrace.runner import Options, run_triage
from agenttrace.settings import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agenttrace")
    parser.add_argument(
        "incident", help="a candidate id, or with --live owner/repo#123 or owner/repo/runs/456"
    )
    parser.add_argument("--live", action="store_true", help="read GitHub (needs GH_TOKEN)")
    parser.add_argument("--pgvector", action="store_true", help="search the runbook in Postgres")
    parser.add_argument("--cache", action="store_true", help="reuse earlier replies from Redis")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", action="store_true", help="save the model's replies")
    mode.add_argument("--replay", action="store_true", help="use saved replies, no model")
    args = parser.parse_args(argv)
    try:
        options = Options(args.live, args.pgvector, args.cache, args.record, args.replay)
        outcome = asyncio.run(run_triage(args.incident, options, Settings()))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(outcome.report(), indent=2, ensure_ascii=False))
    return 0 if outcome.result.status == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
