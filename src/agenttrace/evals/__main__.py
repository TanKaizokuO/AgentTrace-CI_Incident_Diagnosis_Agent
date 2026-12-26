"""`python -m agenttrace.evals run|report|compare|sheet|calibrate|cache`, run from the repo root.

Exit codes: 0 done or passed, 1 failed or incomplete, 2 error, 3 no baseline yet.
"""

import argparse
import asyncio
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from agenttrace.claude_code import ClaudeCodeProvider
from agenttrace.dataset.schema import GoldenCase
from agenttrace.evals import cache_eval
from agenttrace.evals.calibrate import (
    CALIBRATION,
    calibrate,
    read_verdicts,
    write_sheet,
)
from agenttrace.evals.cases import load_cases, load_held_out, select
from agenttrace.evals.gate import (
    BASELINE,
    MARGIN,
    NO_BASELINE,
    GateResult,
    baseline_from,
    compare,
    load_baseline,
)
from agenttrace.evals.report import summarize, to_markdown, write_report
from agenttrace.evals.runner import (
    CaseResult,
    Mode,
    RunBudget,
    RunConfig,
    RunMeta,
    RunStore,
    run_cases,
)
from agenttrace.llm import ModelProvider, ProviderError
from agenttrace.recorded import RecordingProvider, ReplayProvider
from agenttrace.settings import Settings
from agenttrace.tools import open_toolbox

RECORDINGS = Path("evals/recordings")
RESULTS = Path("evals/results")
MAX_RUN_TOKENS = 5_000_000
EXIT = {"pass": 0, "fail": 1, "no_baseline": 3}


def providers(mode: Mode, settings: Settings) -> Callable[[str], ModelProvider]:
    """Recordings are kept per model and per case.

    Every case's first prompt is the same, so one shared folder would mix up their replies.
    """

    def make(name: str) -> ModelProvider:
        folder = RECORDINGS / settings.claude_model / name
        if mode == "replay":
            return ReplayProvider(folder)
        live = ClaudeCodeProvider(settings.claude_model, settings.claude_timeout_s)
        return RecordingProvider(live, folder) if mode == "record" else live

    return make


def _mode(args: argparse.Namespace) -> Mode:
    if args.replay:
        return "replay"
    return "record" if args.record else "live"


async def _execute(
    cases: list[GoldenCase],
    settings: Settings,
    mode: Mode,
    judge: bool,
    concurrency: int,
    store: RunStore,
    budget: RunBudget | None = None,
    fresh: bool = False,
) -> tuple[RunMeta, list[CaseResult]]:
    config = RunConfig(
        mode=mode,
        model=settings.claude_model,
        judge=judge,
        max_tool_rounds=settings.max_tool_rounds,
        max_tokens=settings.max_tokens,
        max_inr=settings.max_inr,
        inr_per_usd=settings.inr_per_usd,
        concurrency=concurrency,
    )
    async with open_toolbox(Path.cwd(), settings) as tools:
        return await run_cases(
            cases, providers(mode, settings), tools, config, store, budget, fresh
        )


def run(args: argparse.Namespace, settings: Settings) -> int:
    mode = _mode(args)
    cases = select(load_cases(), load_held_out(), args.cases, args.held_out)
    # A replay spends nothing, so it is limited only when asked.
    tokens = args.max_run_tokens or (None if mode == "replay" else MAX_RUN_TOKENS)
    budget = RunBudget(tokens, args.max_run_inr, settings.inr_per_usd)
    store = RunStore(args.out or RESULTS / mode)
    meta, results = asyncio.run(
        _execute(
            cases,
            settings,
            mode,
            not args.no_judge,
            args.concurrency,
            store,
            budget,
            args.fresh,
        )
    )
    summary = summarize(meta, results)
    write_report(store.folder, summary)
    print(to_markdown(summary))
    return 0 if summary["complete"] else 1


def report(args: argparse.Namespace) -> int:
    store = RunStore(args.out)
    meta, found = store.meta(), store.results()
    summary = summarize(meta, [found[i] for i in meta.selected if i in found])
    write_report(store.folder, summary)
    print(to_markdown(summary))
    return 0


def _finish(gate: GateResult, details: str, markdown: Path | None) -> int:
    verdict = {"pass": "passed", "fail": "FAILED", "no_baseline": "no baseline yet"}[gate.status]
    text = "\n".join([f"## Eval gate: {verdict}", "", *[f"- {m}" for m in gate.messages]])
    text += f"\n\n{details}" if details else "\n"
    if markdown:
        markdown.write_text(text, encoding="utf-8")
    print(text)
    return EXIT[gate.status]


def gate_command(args: argparse.Namespace, settings: Settings) -> int:
    """Replays the recordings from scratch, then compares or writes the baseline."""
    baseline = None if args.write_baseline else load_baseline(args.baseline)
    if baseline is None and not args.write_baseline:
        return _finish(NO_BASELINE, "", args.markdown)
    judge = not args.no_judge if baseline is None else baseline.judge
    cases = select(load_cases(), load_held_out())
    with tempfile.TemporaryDirectory(prefix="agenttrace-evals-") as folder:
        meta, results = asyncio.run(
            _execute(cases, settings, "replay", judge, args.concurrency, RunStore(Path(folder)))
        )
    details = to_markdown(summarize(meta, results))
    if baseline is None:
        written = baseline_from(meta, results)
        args.baseline.write_text(written.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"{details}\nbaseline written to {args.baseline}")
        return 0
    return _finish(compare(baseline, meta, results, args.margin), details, args.markdown)


def sheet(args: argparse.Namespace) -> int:
    count = write_sheet(args.csv, load_cases(), list(RunStore(args.out).results().values()))
    print(f"{count} rows written to {args.csv}; a person answers with evals/judge_ui.py")
    return 0


def calibration(args: argparse.Namespace, settings: Settings) -> int:
    verdicts = read_verdicts(args.csv)
    judged = len(verdicts.rows)
    observed, kappa = asyncio.run(calibrate(verdicts.rows, providers(_mode(args), settings)))
    value = "undefined" if kappa is None else f"{kappa:.3f}"
    left = verdicts.unsure + verdicts.unanswered
    print(
        f"{judged} rows judged, {left} not judged ({verdicts.unsure} not sure, "
        f"{verdicts.unanswered} unanswered). "
        f"Raw agreement {100 * observed:.1f}%, Cohen's kappa {value}."
    )
    return 0


async def _capture(settings: Settings) -> list[cache_eval.Call]:
    make = providers("replay", settings)
    calls: list[cache_eval.Call] = []
    async with open_toolbox(Path.cwd(), settings) as tools:
        for case in select(load_cases(), load_held_out()):
            calls += await cache_eval.capture(case, make(case.id), tools, settings)
    return calls


def cache(settings: Settings) -> int:
    calls = asyncio.run(_capture(settings))
    print(cache_eval.to_markdown(calls, cache_eval.measure(calls)))
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="python -m agenttrace.evals")
    commands = top.add_subparsers(dest="command", required=True)

    def add_mode(command: argparse.ArgumentParser) -> None:
        mode = command.add_mutually_exclusive_group()
        mode.add_argument("--record", action="store_true", help="live, and save the replies")
        mode.add_argument("--replay", action="store_true", help="saved replies, no model")

    one = commands.add_parser("run", help="run cases and score them")
    add_mode(one)
    which = one.add_mutually_exclusive_group()
    which.add_argument("--cases", nargs="+", metavar="ID")
    which.add_argument("--held-out", action="store_true", help="only the held-out cases")
    one.add_argument("--out", type=Path, help="run folder; the same folder resumes")
    one.add_argument("--fresh", action="store_true", help="discard what the folder holds")
    one.add_argument("--concurrency", type=int, default=1, choices=range(1, 5))
    one.add_argument("--max-run-tokens", type=int)
    one.add_argument("--max-run-inr", type=float)
    one.add_argument("--no-judge", action="store_true")

    two = commands.add_parser("report", help="rebuild the report of a run folder")
    two.add_argument("--out", type=Path, required=True)

    three = commands.add_parser("compare", help="the CI gate: replay and compare")
    three.add_argument("--baseline", type=Path, default=BASELINE)
    three.add_argument("--margin", type=float, default=MARGIN, help="allowed drop, 0 to 1")
    three.add_argument("--markdown", type=Path)
    three.add_argument("--concurrency", type=int, default=4, choices=range(1, 5))
    three.add_argument("--write-baseline", action="store_true")
    three.add_argument("--no-judge", action="store_true", help="only with --write-baseline")

    four = commands.add_parser("sheet", help="write the CSV for human verdicts")
    four.add_argument("--out", type=Path, required=True)
    four.add_argument("--csv", type=Path, default=CALIBRATION)

    five = commands.add_parser("calibrate", help="compare the judge with human verdicts")
    add_mode(five)
    five.add_argument("--csv", type=Path, default=CALIBRATION)

    commands.add_parser("cache", help="measure the cache on recorded replies")
    return top


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "run":
            return run(args, Settings())
        if args.command == "report":
            return report(args)
        if args.command == "compare":
            return gate_command(args, Settings())
        if args.command == "sheet":
            return sheet(args)
        if args.command == "cache":
            return cache(Settings())
        return calibration(args, Settings())
    except (ValueError, ProviderError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
