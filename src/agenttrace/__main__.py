"""`python -m agenttrace <incident>`, run from the repo root. Prints the result as JSON."""

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

from agenttrace.agent import TriageAgent
from agenttrace.budget import Budget
from agenttrace.claude_code import ClaudeCodeProvider
from agenttrace.diagnosis import TriageResult
from agenttrace.incidents import opaque_ref
from agenttrace.llm import ModelProvider
from agenttrace.recorded import RecordingProvider, ReplayProvider
from agenttrace.settings import Settings
from agenttrace.tools import open_toolbox

RECORDINGS = Path("evals/recordings")


def report(result: TriageResult, budget: Budget) -> str:
    return json.dumps(
        {
            "status": result.status,
            "stop_reason": result.stop_reason,
            "detail": result.detail,
            "diagnosis": result.diagnosis.model_dump() if result.diagnosis else None,
            "tools": [{"tool": o.tool, "query": o.query, "ok": o.ok} for o in result.observations],
            "injection_findings": result.injection_findings,
            "dropped_evidence": [e.model_dump() for e in result.dropped_evidence],
            "usage": asdict(result.usage),
            "equivalent_inr": round(budget.spent_inr, 2),
        },
        indent=2,
        ensure_ascii=False,
    )


async def triage(args: argparse.Namespace, settings: Settings) -> int:
    provider: ModelProvider
    if args.replay:
        provider = ReplayProvider(RECORDINGS)
    else:
        provider = ClaudeCodeProvider(settings.claude_model, settings.claude_timeout_s)
        if args.record:
            provider = RecordingProvider(provider, RECORDINGS)
    budget = Budget(settings.max_tokens, settings.max_inr, settings.inr_per_usd)
    ref = args.incident if args.live else opaque_ref(args.incident)
    async with open_toolbox(Path.cwd(), settings, live=args.live, pgvector=args.pgvector) as tools:
        result = await TriageAgent(provider, tools, settings.max_tool_rounds).run(ref, budget)
    print(report(result, budget))
    return 0 if result.status == "complete" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agenttrace")
    parser.add_argument(
        "incident", help="a candidate id, or with --live owner/repo#123 or owner/repo/runs/456"
    )
    parser.add_argument("--live", action="store_true", help="read GitHub (needs GH_TOKEN)")
    parser.add_argument("--pgvector", action="store_true", help="search the runbook in Postgres")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", action="store_true", help="save the model's replies")
    mode.add_argument("--replay", action="store_true", help="use saved replies, no model")
    args = parser.parse_args(argv)
    if args.live and args.record:
        parser.error("--record is for saved incidents: live text must not be committed")
    try:
        return asyncio.run(triage(args, Settings()))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
