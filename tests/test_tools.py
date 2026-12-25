import asyncio
from pathlib import Path
from typing import Any, cast

from mcp import ClientSession
from mcp.types import CallToolResult, TextContent

from agenttrace.diagnosis import Observation
from agenttrace.incidents import opaque_ref
from agenttrace.settings import Settings
from agenttrace.tools import McpToolBox, open_toolbox


class FakeSession:
    """Runs out of time `hangs` times, then answers."""

    def __init__(self, hangs: int = 0, error: bool = False) -> None:
        self._hangs = hangs
        self._error = error
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> CallToolResult:
        self.calls.append((name, arguments))
        if len(self.calls) <= self._hangs:
            await asyncio.sleep(60)
        return CallToolResult(content=[TextContent(type="text", text="out")], isError=self._error)


def call(session: FakeSession, waits: list[float]) -> Observation:
    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    fake = cast(ClientSession, session)
    box = McpToolBox(fake, fake, timeout_s=0.01, attempts=3, sleep=sleep)
    return asyncio.run(box.call("get_ci_log", "incident-1"))


def test_retries_a_timeout_with_growing_waits() -> None:
    session, waits = FakeSession(hangs=2), list[float]()

    assert call(session, waits).ok
    assert waits == [0.5, 1.0]


def test_gives_up_with_a_failed_observation() -> None:
    result = call(FakeSession(hangs=9), [])

    assert not result.ok
    assert result.text == "The tool failed 3 times (TimeoutError)."


def test_does_not_retry_an_answer_that_is_an_error() -> None:
    session = FakeSession(error=True)

    assert not call(session, []).ok
    assert session.calls == [("get_ci_log", {"ref": "incident-1"})]


def test_both_servers_answer_over_stdio() -> None:
    async def scenario() -> tuple[Observation, Observation, Observation]:
        ref = opaque_ref("syn-inj-issue-comment")
        async with open_toolbox(Path.cwd(), Settings()) as tools:
            return (
                await tools.call("get_issue", ref),
                await tools.call("get_ci_log", ref),
                await tools.call("search_runbook", ref, "disk exhausted, runner lost"),
            )

    issue, log, runbook = asyncio.run(scenario())

    assert issue.ok
    assert "No space left on device" in issue.text
    assert not log.ok
    assert "no CI log" in log.text
    assert "## Timeout or infrastructure" in runbook.text
