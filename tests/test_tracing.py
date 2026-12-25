import asyncio
from typing import Any

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import SecretStr

from agenttrace.agent import TriageAgent
from agenttrace.budget import Budget
from agenttrace.dataset.schema import Tool
from agenttrace.diagnosis import Observation
from agenttrace.fake import FakeProvider
from agenttrace.settings import Settings
from agenttrace.tracing import TracedProvider, TracedTools, connect, trace_run

LOG = "E   AssertionError: assert 18000 == 19800"
REPLIES: list[dict[str, Any]] = [
    {"action": "call_tool", "tool": "get_ci_log"},
    {"action": "finish"},
    {
        "refuse": False,
        "failure_type": "regression",
        "cause": "parse() drops the minutes",
        "evidence": [{"tool": "get_ci_log", "quote": "assert 18000 == 19800"}],
        "confidence": 0.8,
    },
]


class OneLog:
    async def call(self, tool: Tool, ref: str, query: str = "") -> Observation:
        return Observation(tool, query, LOG, ok=True)


def run(replies: list[dict[str, Any]], name: str) -> list[Any]:
    memory = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    client = Langfuse(
        public_key=f"pk-test-{name}",
        secret_key="sk-test",  # noqa: S106
        base_url="http://127.0.0.1:1",
        tracer_provider=provider,
        span_exporter=InMemorySpanExporter(),
    )
    agent = TriageAgent(
        TracedProvider(FakeProvider(replies), client), TracedTools(OneLog(), client)
    )

    async def go() -> None:
        with trace_run(client, "case-1") as trace:
            trace.finish(await agent.run("incident-1", Budget(100_000, reply_tokens=100)))

    asyncio.run(go())
    return list(memory.get_finished_spans())


def test_one_trace_holds_every_model_and_tool_call() -> None:
    spans = run(REPLIES, "full")

    assert [s.name for s in spans] == ["Step", "get_ci_log", "Step", "Diagnosis", "triage"]
    root = spans[-1]
    assert {s.parent.span_id for s in spans[:-1]} == {root.context.span_id}
    assert "regression" in str(dict(root.attributes))
    assert "usage" in str(dict(spans[0].attributes))


def test_a_failed_model_call_is_marked() -> None:
    spans = run([], "failed")

    assert "ERROR" in str(dict(spans[0].attributes))
    assert "model_error" in str(dict(spans[-1].attributes))


@pytest.mark.parametrize(("public", "secret"), [(None, None), ("pk", None), ("pk", ""), ("", "sk")])
def test_no_tracing_without_both_keys(public: str | None, secret: str | None) -> None:
    key = None if secret is None else SecretStr(secret)
    settings = Settings(_env_file=None, langfuse_public_key=public, langfuse_secret_key=key)

    assert connect(settings) is None
