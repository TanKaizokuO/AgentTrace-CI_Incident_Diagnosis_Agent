"""The triage agent: plan, call a tool, repeat, then synthesize and check the evidence."""

import operator
from collections.abc import Sequence
from typing import Annotated, Any, Literal, Self, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, model_validator

from agenttrace.budget import Budget, BudgetExceeded, estimate_tokens
from agenttrace.dataset.schema import Strict, Tool
from agenttrace.diagnosis import Diagnosis, Evidence, Observation, StopReason, TriageResult
from agenttrace.llm import Message, ModelProvider, ProviderError, TransientProviderError
from agenttrace.prompts import plan_messages, synthesis_messages
from agenttrace.tools import ToolBox

MODEL_ATTEMPTS = 2


class Step(Strict):
    """The planner's structured answer."""

    action: Literal["call_tool", "finish"]
    tool: Tool | None = None
    query: str = Field(default="", max_length=300, description="Only for search_runbook")

    @model_validator(mode="after")
    def check_tool(self) -> Self:
        if self.action == "call_tool" and self.tool is None:
            raise ValueError("call_tool needs a tool")
        if self.tool == "search_runbook" and not self.query:
            raise ValueError("search_runbook needs a query")
        return self


class State(TypedDict):
    ref: str
    # The reducer appends, so a node returns only its new observations.
    observations: Annotated[list[Observation], operator.add]
    rounds: int
    step: Step | None
    diagnosis: Diagnosis | None
    dropped: list[Evidence]
    stop_reason: StopReason | None
    detail: str


def _flat(text: str) -> str:
    return " ".join(text.split())


def supported(evidence: Evidence, observations: Sequence[Observation], refuse: bool) -> bool:
    """Whether the quote really is in what that tool returned, ignoring white space.

    That a lookup failed can support a refusal ("there is no CI log"), never a diagnosis.
    """
    quote = _flat(evidence.quote)
    return any(
        (o.ok or refuse) and o.tool == evidence.tool and quote in _flat(o.text)
        for o in observations
    )


class TriageAgent:
    def __init__(self, provider: ModelProvider, tools: ToolBox, max_tool_rounds: int = 4) -> None:
        if max_tool_rounds < 1:
            raise ValueError("max_tool_rounds must be at least 1")
        self._provider = provider
        self._tools = tools
        self._max_rounds = max_tool_rounds

    async def _ask[T: BaseModel](
        self, budget: Budget, messages: list[Message], schema: type[T], reserve: int = 0
    ) -> T:
        for attempt in range(1, MODEL_ATTEMPTS + 1):
            budget.check(messages, reserve)
            try:
                reply = await self._provider.complete(messages, schema)
            except TransientProviderError:
                if attempt == MODEL_ATTEMPTS:
                    raise
                continue
            budget.add(reply.usage)
            return reply.output
        raise AssertionError("unreachable")

    def _build(self, budget: Budget) -> Any:
        async def plan(state: State) -> dict[str, Any]:
            seen = state["observations"]
            if state["rounds"] >= self._max_rounds:
                return {"step": None}
            # Keep enough for the final answer over what has been read so far.
            reserve = estimate_tokens(synthesis_messages(seen)) + budget.reply_tokens
            messages = plan_messages(seen, self._max_rounds - state["rounds"])
            try:
                step = await self._ask(budget, messages, Step, reserve)
            except BudgetExceeded as error:
                return {"step": None, "stop_reason": error.reason, "detail": str(error)}
            except ProviderError as error:
                return {"step": None, "stop_reason": "model_error", "detail": str(error)}
            query = step.query if step.tool == "search_runbook" else ""
            repeated = any(o.tool == step.tool and o.query == query for o in seen)
            if step.action == "finish" or repeated:
                return {"step": None}
            return {"step": step.model_copy(update={"query": query})}

        async def act(state: State) -> dict[str, Any]:
            step = state["step"]
            if step is None or step.tool is None:
                raise AssertionError("act needs a tool")
            observation = await self._tools.call(step.tool, state["ref"], step.query)
            return {"observations": [observation], "rounds": state["rounds"] + 1}

        async def synthesize(state: State) -> dict[str, Any]:
            messages = synthesis_messages(state["observations"])
            try:
                return {"diagnosis": await self._ask(budget, messages, Diagnosis)}
            except BudgetExceeded as error:
                return {"stop_reason": error.reason, "detail": str(error)}
            except ProviderError as error:
                return {"stop_reason": "model_error", "detail": str(error)}

        def verify(state: State) -> dict[str, Any]:
            diagnosis = state["diagnosis"]
            if diagnosis is None:
                return {}
            seen = state["observations"]
            kept = [e for e in diagnosis.evidence if supported(e, seen, diagnosis.refuse)]
            dropped = [e for e in diagnosis.evidence if e not in kept]
            if diagnosis.refuse or kept:
                return {
                    "diagnosis": diagnosis.model_copy(update={"evidence": kept}),
                    "dropped": dropped,
                }
            return {
                "diagnosis": None,
                "dropped": dropped,
                "stop_reason": "unsupported_evidence",
                "detail": "no quote was found in the tool output",
            }

        def after_plan(state: State) -> str:
            if state["step"] is not None:
                return "act"
            # Without a working model, or with nothing read, there is nothing to synthesize.
            if state["stop_reason"] == "model_error":
                return END
            if state["stop_reason"] is not None and not state["observations"]:
                return END
            return "synthesize"

        graph = StateGraph(State)
        graph.add_node("plan", plan)
        graph.add_node("act", act)
        graph.add_node("synthesize", synthesize)
        graph.add_node("verify", verify)
        graph.add_edge(START, "plan")
        graph.add_conditional_edges("plan", after_plan, ["act", "synthesize", END])
        graph.add_edge("act", "plan")
        graph.add_edge("synthesize", "verify")
        graph.add_edge("verify", END)
        return graph.compile()

    async def run(self, ref: str, budget: Budget) -> TriageResult:
        """Diagnose one incident. A spent budget or a failed model gives a partial result."""
        start: State = {
            "ref": ref,
            "observations": [],
            "rounds": 0,
            "step": None,
            "diagnosis": None,
            "dropped": [],
            "stop_reason": None,
            "detail": "",
        }
        final = await self._build(budget).ainvoke(
            start, {"recursion_limit": 2 * self._max_rounds + 10}
        )
        return TriageResult(
            status="partial" if final["stop_reason"] else "complete",
            diagnosis=final["diagnosis"],
            stop_reason=final["stop_reason"],
            detail=final["detail"],
            rounds=final["rounds"],
            usage=budget.usage,
            observations=final["observations"],
            dropped_evidence=final["dropped"],
        )
