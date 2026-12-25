"""Save real replies once, then replay them in CI without a model."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ValidationError

from agenttrace.llm import Completion, Message, ModelProvider, ProviderError, Usage


def recording_key(messages: Sequence[Message], schema: type[BaseModel]) -> str:
    """Changes with the prompt and with the schema, so a stale reply is never replayed."""
    content = json.dumps(
        [schema.model_json_schema(), [[m.role, m.content] for m in messages]], sort_keys=True
    )
    return hashlib.sha256(content.encode()).hexdigest()[:32]


class Recording(BaseModel):
    schema_name: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    output: dict[str, object]


class RecordingProvider:
    """Passes calls to a real provider and saves each reply."""

    def __init__(self, inner: ModelProvider, folder: Path) -> None:
        self._inner = inner
        self._folder = folder

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        reply = await self._inner.complete(messages, schema)
        recording = Recording(
            schema_name=schema.__name__,
            model=reply.model,
            input_tokens=reply.usage.input_tokens,
            output_tokens=reply.usage.output_tokens,
            cost_usd=reply.usage.cost_usd,
            output=reply.output.model_dump(mode="json"),
        )
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"{recording_key(messages, schema)}.json"
        path.write_text(recording.model_dump_json(indent=2) + "\n", encoding="utf-8")
        return reply


class ReplayProvider:
    """Answers only from saved replies."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        path = self._folder / f"{recording_key(messages, schema)}.json"
        try:
            recording = Recording.model_validate_json(path.read_text(encoding="utf-8"))
            output = schema.model_validate(recording.output)
        except FileNotFoundError as error:
            raise ProviderError(
                f"no recorded {schema.__name__} for this prompt; record it again"
            ) from error
        except ValidationError as error:
            raise ProviderError(f"recording {path.name} is not valid") from error
        return Completion(
            output=output,
            usage=Usage(
                input_tokens=recording.input_tokens,
                output_tokens=recording.output_tokens,
                cost_usd=recording.cost_usd,
            ),
            model=recording.model,
        )
