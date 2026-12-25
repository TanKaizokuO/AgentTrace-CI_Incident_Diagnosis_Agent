import asyncio
import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from agenttrace.claude_code import build_command, child_env, parse_reply
from agenttrace.fake import FakeProvider
from agenttrace.llm import Message, ProviderError
from agenttrace.recorded import RecordingProvider, ReplayProvider


class Answer(BaseModel):
    cause: str


PROMPT = [Message(role="user", content="why did CI fail")]


def test_no_api_key_or_provider_switch_reaches_the_claude_command() -> None:
    env = child_env(
        {
            "PATH": "/bin",
            "HOME": "/home/x",
            "ANTHROPIC_API_KEY": "k",
            "ANTHROPIC_AUTH_TOKEN": "t",
            "ANTHROPIC_BASE_URL": "https://x.test",
            "CLAUDE_CODE_USE_BEDROCK": "1",
        }
    )

    assert env == {"PATH": "/bin", "HOME": "/home/x"}


def test_the_claude_command_has_no_tools() -> None:
    command = build_command("sonnet", "rules", Answer)

    assert command[command.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in command
    assert json.loads(command[command.index("--json-schema") + 1])["required"] == ["cause"]


def test_reads_the_structured_output_and_all_input_tokens() -> None:
    raw = json.dumps(
        {
            "is_error": False,
            "structured_output": {"cause": "disk full"},
            "usage": {"input_tokens": 3, "cache_read_input_tokens": 10, "output_tokens": 5},
            "total_cost_usd": 0.02,
        }
    )

    reply = parse_reply(raw, Answer, "sonnet")

    assert reply.output.cause == "disk full"
    assert (reply.usage.input_tokens, reply.usage.output_tokens) == (13, 5)
    assert reply.usage.cost_usd == 0.02


@pytest.mark.parametrize(
    "raw", ["not json", "[]", '{"is_error": true}', '{"structured_output": {"wrong": 1}}', "{}"]
)
def test_rejects_an_unusable_reply(raw: str) -> None:
    with pytest.raises(ProviderError):
        parse_reply(raw, Answer, "sonnet")


def test_replays_what_was_recorded_and_nothing_else(tmp_path: Path) -> None:
    recorder = RecordingProvider(FakeProvider([{"cause": "disk full"}]), tmp_path)
    first = asyncio.run(recorder.complete(PROMPT, Answer))

    replay = ReplayProvider(tmp_path)

    assert asyncio.run(replay.complete(PROMPT, Answer)) == first
    changed = [Message(role="user", content="why did CI fail?")]
    with pytest.raises(ProviderError, match="record it again"):
        asyncio.run(replay.complete(changed, Answer))
