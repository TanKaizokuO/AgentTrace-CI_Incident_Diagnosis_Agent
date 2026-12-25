"""The model-provider interface. `claude_code.py` implements it for local runs."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    # Only when the provider reports it. On a subscription it is the equivalent API price.
    cost_usd: float | None = None


@dataclass(frozen=True)
class Completion[T: BaseModel]:
    output: T
    usage: Usage
    model: str


class ProviderError(Exception):
    """A provider could not return output matching the requested schema."""


class TransientProviderError(ProviderError):
    """The call failed for a reason that may pass, such as a timeout. It can be retried."""


class ModelProvider(Protocol):
    """Every model call returns structured output validated against a Pydantic schema."""

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]: ...
