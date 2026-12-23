"""`python -m agenttrace.dataset <collect|sheet|build|validate>`, run from the repo root."""

import argparse
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from agenttrace.dataset import golden
from agenttrace.dataset.collect import Collector
from agenttrace.dataset.github import GitHubError, GitHubReader
from agenttrace.dataset.schema import Sources

SOURCES = Path("evals/sources.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agenttrace.dataset")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect", help="fetch candidates (needs GH_TOKEN, read-only)")
    commands.add_parser("sheet", help="write the labelling sheet, keeping what is filled in")
    commands.add_parser("build", help="turn filled rows into evals/golden.jsonl")
    check = commands.add_parser("validate", help="check evals/golden.jsonl")
    check.add_argument("--m1", action="store_true", help="also require the M1 totals")
    args = parser.parse_args(argv)
    root = Path.cwd()

    try:
        if args.command == "collect":
            token = os.environ.get("GH_TOKEN")
            if not token:
                print("Set GH_TOKEN to a token that can read public repositories.")
                return 2
            sources = Sources.model_validate_json((root / SOURCES).read_text(encoding="utf-8"))
            collector = Collector(GitHubReader(token), root, date.today())
            counts: Counter[str] = collector.collect(sources.sources)
            for name, count in sorted(counts.items()):
                print(f"{count:3} {name}")
            for problem in collector.problems:
                print(f"skipped: {problem}")
        elif args.command == "sheet":
            print(f"{golden.write_sheet(root)} rows in {golden.SHEET}")
        elif args.command == "build":
            built, waiting = golden.build(root, date.today())
            print(f"{built} labelled cases in {golden.GOLDEN}; {waiting} rows still empty")
        else:
            cases = golden.validate(root, m1=args.m1)
            refused = sum(c.refuse for c in cases)
            adversarial = sum(c.adversarial for c in cases)
            print(f"valid: {len(cases)} cases, {refused} refuse, {adversarial} adversarial")
    except (GitHubError, ValueError) as error:
        print(f"error: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
