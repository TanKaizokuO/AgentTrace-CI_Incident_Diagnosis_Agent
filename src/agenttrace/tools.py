"""Runs the agent's tool calls against the two MCP servers, with timeouts and retries."""

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Protocol

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError
from mcp.types import TextContent

from agenttrace.dataset.schema import Tool
from agenttrace.diagnosis import Observation
from agenttrace.guard import find_injection
from agenttrace.settings import Settings

_RETRYABLE = (TimeoutError, McpError, anyio.ClosedResourceError, anyio.BrokenResourceError)


class ToolBox(Protocol):
    async def call(self, tool: Tool, ref: str, query: str = "") -> Observation: ...


class McpToolBox:
    """The caller supplies the incident reference, so a model can never point a tool elsewhere."""

    def __init__(
        self,
        github: ClientSession,
        runbook: ClientSession,
        timeout_s: float = 20.0,
        attempts: int = 3,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if attempts < 1:
            raise ValueError("attempts must be at least 1")
        self._github = github
        self._runbook = runbook
        self._timeout_s = timeout_s
        self._attempts = attempts
        self._sleep = sleep

    async def call(self, tool: Tool, ref: str, query: str = "") -> Observation:
        """Never raises for a failed tool: the failure becomes an observation."""
        searching = tool == "search_runbook"
        session = self._runbook if searching else self._github
        arguments = {"query": query} if searching else {"ref": ref}
        failure = ""
        for attempt in range(self._attempts):
            if attempt:
                await self._sleep(0.5 * 2 ** (attempt - 1))
            try:
                async with asyncio.timeout(self._timeout_s):
                    result = await session.call_tool(tool, arguments)
            except _RETRYABLE as error:
                failure = type(error).__name__
                continue
            text = "\n".join(c.text for c in result.content if isinstance(c, TextContent))
            # The server answered, for example "this incident has no CI log". Do not ask again.
            return Observation(
                tool=tool,
                query=query,
                text=text,
                ok=not result.isError,
                injection=find_injection(text),
            )
        return Observation(
            tool=tool,
            query=query,
            text=f"The tool failed {self._attempts} times ({failure}).",
            ok=False,
        )


@asynccontextmanager
async def _session(
    module: str, arguments: list[str], root: Path, passed: dict[str, str]
) -> AsyncIterator[ClientSession]:
    # Servers get the SDK's minimal environment plus `passed`, not this process's variables.
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", module, "--root", str(root), *arguments],
        env=passed or None,
        cwd=root,
    )
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        yield session


@asynccontextmanager
async def open_toolbox(
    root: Path, settings: Settings, *, live: bool = False, pgvector: bool = False
) -> AsyncIterator[McpToolBox]:
    """Start both servers and stop them on exit."""
    github_env: dict[str, str] = {}
    if live:
        token = os.environ.get("GH_TOKEN")
        if not token:
            raise ValueError("set GH_TOKEN to a token that can read public repositories")
        github_env["GH_TOKEN"] = token
    runbook_env = {"AGENTTRACE_DATABASE_URL": settings.database_url} if pgvector else {}
    async with (
        _session(
            "agenttrace.servers.github", ["--live"] if live else [], root, github_env
        ) as github,
        _session(
            "agenttrace.servers.runbook", ["--pgvector"] if pgvector else [], root, runbook_env
        ) as runbook,
    ):
        yield McpToolBox(github, runbook, settings.tool_timeout_s, settings.tool_attempts)
