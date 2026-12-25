"""One triage run from start to finish, shared by the command line and the HTTP API."""

from contextlib import nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from redis.asyncio import Redis

from agenttrace.agent import TriageAgent
from agenttrace.budget import Budget
from agenttrace.cache import CachedProvider, CacheStats, RedisStore, open_redis
from agenttrace.claude_code import ClaudeCodeProvider
from agenttrace.diagnosis import TriageResult
from agenttrace.incidents import opaque_ref
from agenttrace.llm import ModelProvider
from agenttrace.recorded import RecordingProvider, ReplayProvider
from agenttrace.settings import Settings
from agenttrace.tools import ToolBox, open_toolbox
from agenttrace.tracing import TracedProvider, TracedTools, connect, trace_run

RECORDINGS = Path("evals/recordings")


@dataclass(frozen=True)
class Options:
    live: bool = False
    pgvector: bool = False
    cache: bool = False
    record: bool = False
    replay: bool = False

    def __post_init__(self) -> None:
        if self.live and self.record:
            raise ValueError("only saved incidents are recorded: live text must not be committed")
        if self.live and self.replay:
            raise ValueError("a live incident has no saved replies")


@dataclass(frozen=True)
class Outcome:
    result: TriageResult
    spent_inr: float
    cache: CacheStats | None = None

    def report(self) -> dict[str, Any]:
        result = self.result
        return {
            "status": result.status,
            "stop_reason": result.stop_reason,
            "detail": result.detail,
            "diagnosis": result.diagnosis.model_dump() if result.diagnosis else None,
            "tools": [{"tool": o.tool, "query": o.query, "ok": o.ok} for o in result.observations],
            "injection_findings": result.injection_findings,
            "dropped_evidence": [e.model_dump() for e in result.dropped_evidence],
            "usage": asdict(result.usage),
            "equivalent_inr": round(self.spent_inr, 2),
            "cache": asdict(self.cache) if self.cache else None,
        }


def _model(incident: str, options: Options, settings: Settings) -> ModelProvider:
    # One folder per model and incident, the same as the evaluation harness uses.
    folder = RECORDINGS / settings.claude_model / incident
    if options.replay:
        return ReplayProvider(folder)
    model = ClaudeCodeProvider(settings.claude_model, settings.claude_timeout_s)
    return RecordingProvider(model, folder) if options.record else model


async def run_triage(incident: str, options: Options, settings: Settings) -> Outcome:
    """`incident` is a saved incident's id or, when live, a GitHub reference."""
    provider = _model(incident, options, settings)
    cached: CachedProvider | None = None
    redis: Redis | None = None
    if options.cache:
        redis = open_redis(settings.redis_url)
        store = RedisStore(redis, settings.cache_ttl_s)
        cached = CachedProvider(provider, store, settings.claude_model, settings.cache_threshold)
        provider = cached
    tracer = connect(settings)
    if tracer:
        provider = TracedProvider(provider, tracer)
    budget = Budget(settings.max_tokens, settings.max_inr, settings.inr_per_usd)
    ref = incident if options.live else opaque_ref(incident)
    try:
        async with open_toolbox(
            Path.cwd(), settings, live=options.live, pgvector=options.pgvector
        ) as box:
            tools: ToolBox = TracedTools(box, tracer) if tracer else box
            agent = TriageAgent(provider, tools, settings.max_tool_rounds)
            with trace_run(tracer, incident) if tracer else nullcontext() as trace:
                result = await agent.run(ref, budget)
                if trace:
                    trace.finish(result)
    finally:
        if tracer:
            tracer.flush()
        if redis:
            await redis.aclose()
    return Outcome(result, budget.spent_inr, cached.stats if cached else None)
