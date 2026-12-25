"""How often would the cache help, and how often would it give a wrong answer? No model is called.

Every prompt of the recorded runs is looked up twice: as a rerun of the same incident with new
times, ids and hashes, and against the answers of all other incidents.
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from agenttrace.agent import TriageAgent
from agenttrace.budget import Budget
from agenttrace.cache import Entry, namespace, quotes_hold, similarity, user_text
from agenttrace.dataset.schema import GoldenCase
from agenttrace.guard import find_injection
from agenttrace.incidents import opaque_ref
from agenttrace.llm import Completion, Message, ModelProvider
from agenttrace.runbook import embed
from agenttrace.settings import Settings
from agenttrace.tools import ToolBox

THRESHOLDS = (0.99, 0.98, 0.95, 0.9, 0.85, 0.8)
_CHANGING = re.compile(r"\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b|\d{4}-\d\d-\d\dT[\d:.]+Z?|\b\d{5,}\b")


@dataclass(frozen=True)
class Call:
    case: str
    space: str
    text: str
    planted: bool
    first: bool
    entry: Entry


def rerun(text: str) -> str:
    """The same incident seen again: other times, run ids and commit hashes of equal length."""

    def other(match: re.Match[str]) -> str:
        digits = hashlib.sha256(f"rerun:{match[0]}".encode()).hexdigest()
        fresh = iter(digits * 2)
        return "".join(str(int(next(fresh), 16) % 10) if c.isdigit() else c for c in match[0])

    return _CHANGING.sub(other, text)


class _Capture:
    def __init__(self, inner: ModelProvider, case: str, model: str) -> None:
        self._inner = inner
        self._case = case
        self._model = model
        self.calls: list[Call] = []

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        reply = await self._inner.complete(messages, schema)
        text = user_text(messages)
        entry = Entry(
            vector=embed(text),
            output=reply.output.model_dump(mode="json"),
            model=reply.model,
            input_tokens=reply.usage.input_tokens,
            output_tokens=reply.usage.output_tokens,
            cost_usd=reply.usage.cost_usd,
        )
        space = namespace(self._model, messages, schema)
        planted = bool(find_injection(text))
        self.calls.append(Call(self._case, space, text, planted, not self.calls, entry))
        return reply


async def capture(
    case: GoldenCase, provider: ModelProvider, tools: ToolBox, settings: Settings
) -> list[Call]:
    watched = _Capture(provider, case.id, settings.claude_model)
    agent = TriageAgent(watched, tools, settings.max_tool_rounds)
    result = await agent.run(opaque_ref(case.id), Budget(settings.max_tokens))
    if result.stop_reason == "model_error":
        raise ValueError(f"{case.id}: {result.detail}")
    return watched.calls


def harmless(own: dict[str, object], borrowed: dict[str, object]) -> bool:
    """Whether an answer to another incident does no damage here.

    A planner's step does none when it picks the same tool. A diagnosis always does, even with the
    right failure type: its cause belongs to the other incident.
    """
    return "refuse" not in own and all(own.get(n) == borrowed.get(n) for n in ("action", "tool"))


@dataclass(frozen=True)
class Row:
    threshold: float
    rerun_hits: int
    rerun_saved: float
    other_hits: int
    other_wrong: int
    unchecked_hits: int
    unchecked_wrong: int


def measure(calls: Sequence[Call], thresholds: Sequence[float] = THRESHOLDS) -> list[Row]:
    """The first prompt of a run names no incident and is left out: it is identical every time."""
    usable = [c for c in calls if not c.first and not c.planted]
    total = sum(c.entry.cost_usd or 0.0 for c in usable) or 1.0
    again = []
    others = []
    for call in usable:
        text = rerun(call.text)
        holds = quotes_hold(call.entry.output, text)
        again.append((call, similarity(embed(text), call.entry.vector) if holds else -1.0))
        ranked = sorted(
            (
                (similarity(call.entry.vector, o.entry.vector), o)
                for o in usable
                if o.case != call.case and o.space == call.space
            ),
            key=lambda pair: -pair[0],
        )
        checked = next((p for p in ranked if quotes_hold(p[1].entry.output, call.text)), None)
        others.append((call, ranked[0] if ranked else None, checked))
    rows = []
    for limit in thresholds:
        hits = [call for call, score in again if score >= limit]
        plain = [(c, p[1]) for c, p, _ in others if p and p[0] >= limit]
        kept = [(c, p[1]) for c, _, p in others if p and p[0] >= limit]
        rows.append(
            Row(
                threshold=limit,
                rerun_hits=len(hits),
                rerun_saved=sum(c.entry.cost_usd or 0.0 for c in hits) / total,
                other_hits=len(kept),
                other_wrong=sum(not harmless(c.entry.output, o.entry.output) for c, o in kept),
                unchecked_hits=len(plain),
                unchecked_wrong=sum(not harmless(c.entry.output, o.entry.output) for c, o in plain),
            )
        )
    return rows


def to_markdown(calls: Sequence[Call], rows: Sequence[Row]) -> str:
    first = [c for c in calls if c.first]
    planted = sum(c.planted for c in calls)
    usable = len(calls) - len(first) - sum(c.planted and not c.first for c in calls)
    spent = sum(c.entry.cost_usd or 0.0 for c in calls) or 1.0
    share = sum(c.entry.cost_usd or 0.0 for c in first) / spent
    lines = [
        "## Cache, measured on recorded replies",
        "",
        f"{len(calls)} model calls of {len(first)} runs. The first call of a run is the same "
        f"prompt every time ({len(first)} calls, {share:.1%} of the cost). {planted} calls hold "
        f"planted instructions and are never cached. The table is about the other {usable}.",
        "",
        "| Threshold | Rerun: reused | Rerun: cost saved | Other incident: reused | of these wrong "
        "| No quote check: reused | of these wrong |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {r.threshold:.2f} | {r.rerun_hits}/{usable} | {r.rerun_saved:.1%} | {r.other_hits} | "
        f"{r.other_wrong} | {r.unchecked_hits} | {r.unchecked_wrong} |"
        for r in rows
    ]
    return "\n".join(lines) + "\n"
