"""A scripted provider so tests and CI never need a live model."""

from collections import deque
from collections.abc import Iterable, Mapping, Sequence

from pydantic import BaseModel, ValidationError

from agenttrace.llm import Completion, Message, ProviderError, Usage


class FakeProvider:
    """Returns the scripted replies in order and records what it was asked."""

    def __init__(self, replies: Iterable[Mapping[str, object]]) -> None:
        self._replies = deque(replies)
        self.calls: list[tuple[Message, ...]] = []

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        self.calls.append(tuple(messages))
        if not self._replies:
            raise ProviderError("FakeProvider has no scripted reply left")
        try:
            output = schema.model_validate(self._replies.popleft())
        except ValidationError as error:
            raise ProviderError(f"reply does not match {schema.__name__}") from error
        # Word counts: deterministic stand-ins for tokens, so budget tests are repeatable.
        usage = Usage(
            input_tokens=sum(len(m.content.split()) for m in messages),
            output_tokens=len(output.model_dump_json().split()),
        )
        return Completion(output=output, usage=usage, model="fake")
