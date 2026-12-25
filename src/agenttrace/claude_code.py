"""Calls Claude through the local `claude` command, on the owner's subscription.

For local runs only. CI replays recorded replies (`recorded.py`).
"""

import asyncio
import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from agenttrace.llm import (
    Completion,
    Message,
    ProviderError,
    TransientProviderError,
    Usage,
    malformed,
)

# An allowlist, so that an API key or a provider switch in the shell can never cause a paid call.
_ENV = ("HOME", "PATH", "USER", "LANG", "LC_ALL", "TMPDIR", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR")


def child_env(environ: Mapping[str, str]) -> dict[str, str]:
    return {name: environ[name] for name in _ENV if name in environ}


def build_command(model: str, system: str, schema: type[BaseModel]) -> list[str]:
    return [
        "claude",
        "--print",
        "--model",
        model,
        # No built-in tools, no MCP servers and no local customisation: only the prompt counts.
        "--tools",
        "",
        "--strict-mcp-config",
        "--safe-mode",
        "--no-session-persistence",
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(schema.model_json_schema()),
        "--system-prompt",
        system,
    ]


def parse_reply[T: BaseModel](raw: str, schema: type[T], model: str) -> Completion[T]:
    try:
        reply: dict[str, Any] = json.loads(raw)
    except ValueError as error:
        raise ProviderError("claude did not print JSON") from error
    if not isinstance(reply, dict) or reply.get("is_error"):
        raise ProviderError("claude reported an error")
    try:
        output = schema.model_validate(reply.get("structured_output"))
    except ValidationError as error:
        raise malformed(error, schema) from error
    used = reply.get("usage") or {}
    # Cached input still counts against the budget: it is part of what the model read.
    inputs = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    return Completion(
        output=output,
        usage=Usage(
            input_tokens=sum(int(used.get(name) or 0) for name in inputs),
            output_tokens=int(used.get("output_tokens") or 0),
            cost_usd=reply.get("total_cost_usd"),
        ),
        model=model,
    )


class ClaudeCodeProvider:
    def __init__(self, model: str = "sonnet", timeout_s: float = 180.0) -> None:
        self._model = model
        self._timeout_s = timeout_s

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        prompt = "\n\n".join(m.content for m in messages if m.role != "system")
        # An empty folder: nothing of this repository, its labels included, is in reach.
        with tempfile.TemporaryDirectory(prefix="agenttrace-") as folder:
            try:
                process = await asyncio.create_subprocess_exec(
                    *build_command(self._model, system, schema),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    cwd=folder,
                    env=child_env(os.environ),
                )
            except FileNotFoundError as error:
                raise ProviderError("the claude command is not installed") from error
            try:
                async with asyncio.timeout(self._timeout_s):
                    out, _ = await process.communicate(prompt.encode())
            except TimeoutError as error:
                raise TransientProviderError(f"no reply within {self._timeout_s:g} s") from error
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        if process.returncode != 0:
            raise ProviderError(f"claude exited with code {process.returncode}")
        return parse_reply(out.decode("utf-8", errors="replace"), schema, self._model)
