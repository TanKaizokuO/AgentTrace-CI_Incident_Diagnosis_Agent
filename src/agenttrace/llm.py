"""The model-provider interface. `claude_code.py` implements it for local runs."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ValidationError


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
    """The call failed for a reason that may pass: a timeout or a malformed reply."""


def malformed(error: ValidationError, schema: type[BaseModel]) -> TransientProviderError:
    """Names the fields that are wrong, never their content."""
    where = "; ".join(
        f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['type']}"
        for e in error.errors(include_url=False, include_context=False, include_input=False)
    )
    return TransientProviderError(f"reply does not match {schema.__name__} ({where})")


class ModelProvider(Protocol):
    """Every model call returns structured output validated against a Pydantic schema."""

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]: ...
