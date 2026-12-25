"""Langfuse traces: one per run, with a child for every model call and tool call.

Traces hold the full prompts and tool output, so point this only at a Langfuse you control.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from typing import Any

from langfuse import Langfuse
from pydantic import BaseModel

from agenttrace.dataset.schema import Tool
from agenttrace.diagnosis import Observation, TriageResult
from agenttrace.llm import Completion, Message, ModelProvider, ProviderError
from agenttrace.settings import Settings
from agenttrace.tools import ToolBox


def connect(settings: Settings) -> Langfuse | None:
    """None without both keys: tracing is optional."""
    if not settings.langfuse_public_key or settings.langfuse_secret_key is None:
        return None
    secret = settings.langfuse_secret_key.get_secret_value()
    if not secret:
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key, secret_key=secret, base_url=settings.langfuse_host
    )


class TracedProvider:
    """Records each model call. A reply from the cache is marked as such by its model name."""

    def __init__(self, inner: ModelProvider, client: Langfuse) -> None:
        self._inner = inner
        self._client = client

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        with self._client.start_as_current_observation(
            name=schema.__name__, as_type="generation", input=[asdict(m) for m in messages]
        ) as span:
            try:
                reply = await self._inner.complete(messages, schema)
            except ProviderError as error:
                span.update(level="ERROR", status_message=str(error))
                raise
            usage = reply.usage
            span.update(
                output=reply.output.model_dump(mode="json"),
                model=reply.model,
                usage_details={"input": usage.input_tokens, "output": usage.output_tokens},
                cost_details=None if usage.cost_usd is None else {"total": usage.cost_usd},
                metadata={"cached": reply.model.startswith("cache:")},
            )
            return reply


class TracedTools:
    def __init__(self, inner: ToolBox, client: Langfuse) -> None:
        self._inner = inner
        self._client = client

    async def call(self, tool: Tool, ref: str, query: str = "") -> Observation:
        with self._client.start_as_current_observation(
            name=tool, as_type="tool", input={"ref": ref, "query": query}
        ) as span:
            seen = await self._inner.call(tool, ref, query)
            span.update(
                output=seen.text,
                level="DEFAULT" if seen.ok else "WARNING",
                metadata={"injection": list(seen.injection)},
            )
            return seen


class RunTrace:
    """What one run's trace is given at the end."""

    def __init__(self, span: Any) -> None:
        self._span = span

    def finish(self, result: TriageResult) -> None:
        self._span.update(
            output=result.diagnosis.model_dump() if result.diagnosis else None,
            level="DEFAULT" if result.status == "complete" else "WARNING",
            status_message=result.detail or None,
            metadata={
                "status": result.status,
                "stop_reason": result.stop_reason,
                "tool_rounds": result.rounds,
                "injection": result.injection_findings,
            },
        )


@contextmanager
def trace_run(client: Langfuse, ref: str) -> Iterator[RunTrace]:
    """Children find this span through the context, which asyncio tasks copy."""
    with client.start_as_current_observation(
        name="triage", as_type="agent", input={"incident": ref}
    ) as span:
        yield RunTrace(span)
