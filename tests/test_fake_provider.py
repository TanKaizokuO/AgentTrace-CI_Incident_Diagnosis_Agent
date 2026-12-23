import asyncio

import pytest
from pydantic import BaseModel

from agenttrace.fake import FakeProvider
from agenttrace.llm import Message, ModelProvider, ProviderError


class Answer(BaseModel):
    cause: str
    confidence: float


PROMPT = [Message(role="user", content="why did CI fail")]


def test_returns_validated_replies_in_order_and_records_calls() -> None:
    fake = FakeProvider([{"cause": "a", "confidence": 0.5}, {"cause": "b", "confidence": 1}])
    provider: ModelProvider = fake  # mypy checks the fake satisfies the interface

    first = asyncio.run(provider.complete(PROMPT, Answer))
    second = asyncio.run(provider.complete(PROMPT, Answer))

    assert (first.output.cause, second.output.cause) == ("a", "b")
    assert first.usage.input_tokens == 4
    assert fake.calls == [tuple(PROMPT), tuple(PROMPT)]


def test_rejects_a_reply_that_does_not_match_the_schema() -> None:
    provider = FakeProvider([{"cause": "a"}])

    with pytest.raises(ProviderError, match="does not match Answer"):
        asyncio.run(provider.complete(PROMPT, Answer))


def test_fails_loudly_when_the_script_runs_out() -> None:
    provider = FakeProvider([])

    with pytest.raises(ProviderError, match="no scripted reply"):
        asyncio.run(provider.complete(PROMPT, Answer))
