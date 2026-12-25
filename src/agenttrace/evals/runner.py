"""Runs golden cases through the triage agent, with resume and a run-wide budget."""

import asyncio
import hashlib
import json
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from agenttrace import prompts
from agenttrace.agent import TriageAgent
from agenttrace.budget import Budget
from agenttrace.dataset.schema import GoldenCase
from agenttrace.evals.cases import Category, category
from agenttrace.evals.judge import SYSTEM as JUDGE_SYSTEM
from agenttrace.evals.judge import judge
from agenttrace.evals.scores import Checks, deterministic, passed
from agenttrace.incidents import opaque_ref
from agenttrace.llm import Completion, Message, ModelProvider, ProviderError
from agenttrace.tools import ToolBox

Mode = Literal["live", "record", "replay"]
# Kept aside for the judge call of a case.
JUDGE_TOKENS = 6_000


@dataclass(frozen=True)
class RunConfig:
    mode: Mode
    model: str
    judge: bool = True
    max_tool_rounds: int = 4
    max_tokens: int = 60_000
    max_inr: float | None = None
    inr_per_usd: float = 95.56
    concurrency: int = 1


class CaseResult(BaseModel):
    """One scored case. `cause` and `judge_reason` are model text: keep them out of reports."""

    id: str
    category: Category
    status: str
    stop_reason: str | None
    cause: str
    tools: list[str]
    checks: Checks
    judge: bool | None
    judge_reason: str = ""
    passed: bool
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    replay_error: str = ""
    judge_error: str = ""
    model_error: str = ""

    @property
    def retry(self) -> bool:
        """Whether a resumed run should do this case again."""
        return bool(self.replay_error or self.judge_error or self.stop_reason == "model_error")


class RunMeta(BaseModel):
    mode: Mode
    model: str
    judge: bool
    fingerprint: str
    inr_per_usd: float
    selected: list[str]
    not_run: list[str] = []


def fingerprint(config: RunConfig) -> str:
    """Stops a resumed run from mixing results of different prompts or settings."""
    content = json.dumps(
        [
            prompts.RULES,
            prompts.PLAN,
            prompts.SYNTHESIZE,
            JUDGE_SYSTEM,
            config.mode,
            config.model,
            config.judge,
            config.max_tool_rounds,
            config.max_tokens,
            config.max_inr,
        ]
    )
    return hashlib.sha256(content.encode()).hexdigest()[:16]


class RunBudget:
    """Limits one invocation. A case starts only if its whole token allowance still fits.

    Money is known only after a call, so a run can pass `max_inr` by the cases in flight.
    """

    def __init__(
        self,
        max_tokens: int | None = None,
        max_inr: float | None = None,
        inr_per_usd: float = 95.56,
    ) -> None:
        self.max_tokens = max_tokens
        self.max_inr = max_inr
        self.inr_per_usd = inr_per_usd
        self.spent_tokens = 0
        self.spent_usd = 0.0
        self._reserved = 0

    def reserve(self, tokens: int) -> bool:
        if self.max_inr is not None and self.spent_usd * self.inr_per_usd >= self.max_inr:
            return False
        if (
            self.max_tokens is not None
            and self.spent_tokens + self._reserved + tokens > self.max_tokens
        ):
            return False
        self._reserved += tokens
        return True

    def settle(self, reserved: int, used: int, cost_usd: float | None) -> None:
        self._reserved -= reserved
        self.spent_tokens += used
        self.spent_usd += cost_usd or 0.0


class RunStore:
    """A folder with `meta.json` and one line per finished case in `cases.jsonl`."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._meta = folder / "meta.json"
        self._cases = folder / "cases.jsonl"

    def meta(self) -> RunMeta:
        try:
            return RunMeta.model_validate_json(self._meta.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise ValueError(f"no run in {self.folder}") from error

    def write_meta(self, meta: RunMeta) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._meta.write_text(meta.model_dump_json(indent=2) + "\n", encoding="utf-8")

    def results(self) -> dict[str, CaseResult]:
        if not self._cases.exists():
            return {}
        found: dict[str, CaseResult] = {}
        for line in self._cases.read_text(encoding="utf-8").split("\n"):
            try:
                result = CaseResult.model_validate_json(line)
            except ValidationError:
                continue  # blank, or cut short when a run was killed: the case runs again
            found[result.id] = result
        return found

    def add(self, result: CaseResult) -> None:
        with self._cases.open("a", encoding="utf-8") as file:
            file.write(result.model_dump_json() + "\n")

    def start(self, meta: RunMeta, fresh: bool = False) -> dict[str, CaseResult]:
        """Return the results that can be kept, and drop the rest from the file."""
        if fresh:
            self._cases.unlink(missing_ok=True)
        elif self._meta.exists() and self.meta().fingerprint != meta.fingerprint:
            raise ValueError(
                f"{self.folder} holds a run with other prompts or settings; "
                "use --fresh or another --out"
            )
        kept = {k: v for k, v in self.results().items() if not v.retry}
        self.write_meta(meta)
        self._cases.write_text(
            "".join(r.model_dump_json() + "\n" for r in kept.values()), encoding="utf-8"
        )
        return kept


class _Watched:
    """Notes provider errors, which the agent otherwise turns into a partial result."""

    def __init__(self, inner: ModelProvider) -> None:
        self._inner = inner
        self.errors: list[str] = []

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        try:
            return await self._inner.complete(messages, schema)
        except ProviderError as error:
            self.errors.append(str(error))
            raise


async def run_case(
    case: GoldenCase, provider: ModelProvider, tools: ToolBox, config: RunConfig
) -> CaseResult:
    """The agent gets only the opaque reference: no case id and no label."""
    watched = _Watched(provider)
    budget = Budget(config.max_tokens, config.max_inr, config.inr_per_usd)
    agent = TriageAgent(watched, tools, config.max_tool_rounds)
    result = await agent.run(opaque_ref(case.id), budget)
    replay_error = watched.errors[0] if config.mode == "replay" and watched.errors else ""

    checks = deterministic(case, result)
    diagnosis = result.diagnosis
    cause = diagnosis.cause if diagnosis is not None and not diagnosis.refuse else ""
    usage = result.usage
    tokens_in, tokens_out, cost = usage.input_tokens, usage.output_tokens, usage.cost_usd
    needed = config.judge and not case.refuse
    verdict: bool | None = None
    reason = judge_error = ""
    if needed and cause:
        try:
            reply = await judge(watched, case.expected_cause, cause)
        except ProviderError as error:
            judge_error = str(error)
            if config.mode == "replay":
                replay_error = replay_error or judge_error
        else:
            verdict, reason = reply.output.match, reply.output.reason
            tokens_in += reply.usage.input_tokens
            tokens_out += reply.usage.output_tokens
            if reply.usage.cost_usd is not None:
                cost = (cost or 0.0) + reply.usage.cost_usd
    return CaseResult(
        id=case.id,
        category=category(case),
        status=result.status,
        stop_reason=result.stop_reason,
        cause=cause,
        tools=[o.tool for o in result.observations],
        checks=checks,
        judge=verdict,
        judge_reason=reason,
        passed=passed(checks, needed, verdict),
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        cost_usd=cost,
        replay_error=replay_error,
        judge_error=judge_error,
        model_error=result.detail if result.stop_reason == "model_error" else "",
    )


async def run_cases(
    cases: Sequence[GoldenCase],
    make_provider: Callable[[str], ModelProvider],
    tools: ToolBox,
    config: RunConfig,
    store: RunStore,
    budget: RunBudget | None = None,
    fresh: bool = False,
) -> tuple[RunMeta, list[CaseResult]]:
    """`make_provider` takes the case id, so that recordings are kept apart per case."""
    if not 1 <= config.concurrency <= 4:
        raise ValueError("concurrency must be from 1 to 4")
    budget = budget or RunBudget(inr_per_usd=config.inr_per_usd)
    meta = RunMeta(
        mode=config.mode,
        model=config.model,
        judge=config.judge,
        fingerprint=fingerprint(config),
        inr_per_usd=config.inr_per_usd,
        selected=[c.id for c in cases],
    )
    done = store.start(meta, fresh)
    waiting = deque(c for c in cases if c.id not in done)
    allowance = config.max_tokens + (JUDGE_TOKENS if config.judge else 0)

    async def worker() -> None:
        while waiting and budget.reserve(allowance):
            case = waiting.popleft()
            result = await run_case(case, make_provider(case.id), tools, config)
            budget.settle(allowance, result.input_tokens + result.output_tokens, result.cost_usd)
            store.add(result)
            done[case.id] = result

    async with asyncio.TaskGroup() as group:
        for _ in range(config.concurrency):
            group.create_task(worker())
    meta.not_run = [c.id for c in waiting]
    store.write_meta(meta)
    return meta, [done[c.id] for c in cases if c.id in done]
