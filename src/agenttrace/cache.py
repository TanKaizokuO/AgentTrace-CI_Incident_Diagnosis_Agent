"""A cache in front of the model: the same prompt, or one that is nearly the same.

A similar prompt can still be another incident. So a similar answer is reused only when every quote
in it is also in the new prompt, and text with planted instructions is neither stored nor matched.
"""

import hashlib
import json
import logging
import time
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

from agenttrace.guard import find_injection
from agenttrace.llm import Completion, Message, ModelProvider, Usage
from agenttrace.recorded import recording_key
from agenttrace.runbook import EMBEDDER, embed

log = logging.getLogger(__name__)
VERSION = "1"
FREE = Usage(input_tokens=0, output_tokens=0, cost_usd=0.0)


class Entry(BaseModel):
    vector: list[float]
    output: dict[str, object]
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None


class CacheStore(Protocol):
    async def get(self, namespace: str, key: str) -> Entry | None: ...

    async def recent(self, namespace: str) -> list[Entry]: ...

    async def put(self, namespace: str, key: str, entry: Entry) -> None: ...


class MemoryStore:
    """For tests and for measuring. Keeps the newest `limit` entries of each namespace."""

    def __init__(self, limit: int = 500) -> None:
        self._limit = limit
        self._spaces: dict[str, OrderedDict[str, Entry]] = {}

    async def get(self, namespace: str, key: str) -> Entry | None:
        return self._spaces.get(namespace, OrderedDict()).get(key)

    async def recent(self, namespace: str) -> list[Entry]:
        return list(reversed(self._spaces.get(namespace, OrderedDict()).values()))

    async def put(self, namespace: str, key: str, entry: Entry) -> None:
        space = self._spaces.setdefault(namespace, OrderedDict())
        space[key] = entry
        space.move_to_end(key)
        while len(space) > self._limit:
            space.popitem(last=False)


class RedisStore:
    """Entries expire after `ttl_s`. An index of the newest `limit` keys is kept per namespace.

    Similarity is computed here and not in Redis, which has no vector search in this version.
    """

    def __init__(self, client: Redis, ttl_s: int = 7 * 24 * 3600, limit: int = 500) -> None:
        self._redis = client
        self._ttl_s = ttl_s
        self._limit = limit

    @staticmethod
    def _name(namespace: str, key: str = "index") -> str:
        return f"agenttrace:cache:{namespace}:{key}"

    async def get(self, namespace: str, key: str) -> Entry | None:
        raw = await self._redis.get(self._name(namespace, key))
        return None if raw is None else Entry.model_validate_json(raw)

    async def recent(self, namespace: str) -> list[Entry]:
        found = await self._redis.zrange(self._name(namespace), 0, self._limit - 1, desc=True)
        keys = [key.decode() if isinstance(key, bytes) else str(key) for key in found]
        if not keys:
            return []
        rows = await self._redis.mget([self._name(namespace, key) for key in keys])
        return [Entry.model_validate_json(raw) for raw in rows if raw is not None]

    async def put(self, namespace: str, key: str, entry: Entry) -> None:
        index = self._name(namespace)
        async with self._redis.pipeline(transaction=True) as batch:
            batch.set(self._name(namespace, key), entry.model_dump_json(), ex=self._ttl_s)
            batch.zadd(index, {key: time.time()})
            batch.zremrangebyrank(index, 0, -self._limit - 1)
            batch.expire(index, self._ttl_s)
            await batch.execute()


def open_redis(url: str) -> Redis:
    """No retries: the library's own would hold up every model call for seconds."""
    return Redis.from_url(
        url, socket_timeout=2, socket_connect_timeout=2, retry=Retry(NoBackoff(), 0)
    )


def namespace(model: str, messages: Sequence[Message], schema: type[BaseModel]) -> str:
    """Another model, rule text, answer shape or embedder never shares an answer."""
    system = [m.content for m in messages if m.role == "system"]
    content = json.dumps(
        [VERSION, EMBEDDER, model, schema.model_json_schema(), system], sort_keys=True
    )
    return hashlib.sha256(content.encode()).hexdigest()[:24]


def user_text(messages: Sequence[Message]) -> str:
    return "\n\n".join(m.content for m in messages if m.role != "system")


def _flat(text: str) -> str:
    return " ".join(text.split())


def quotes_hold(output: dict[str, object], text: str) -> bool:
    """Whether every evidence quote of an answer is in this prompt too.

    An answer without quotes, such as the planner's next step, says nothing to check.
    """
    evidence = output.get("evidence")
    if not isinstance(evidence, list):
        return True
    flat = _flat(text)
    return all(isinstance(e, dict) and _flat(str(e.get("quote"))) in flat for e in evidence)


def similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine: both vectors have length one."""
    return sum(x * y for x, y in zip(a, b, strict=True))


def best_match(
    vector: list[float], text: str, entries: Sequence[Entry], threshold: float
) -> Entry | None:
    ranked = sorted(entries, key=lambda e: -similarity(vector, e.vector))
    for entry in ranked:
        if similarity(vector, entry.vector) < threshold:
            return None
        if quotes_hold(entry.output, text):
            return entry
    return None


@dataclass
class CacheStats:
    exact: int = 0
    similar: int = 0
    misses: int = 0
    errors: int = 0
    saved_tokens: int = 0
    saved_usd: float = 0.0

    @property
    def calls(self) -> int:
        return self.exact + self.similar + self.misses


class CachedProvider:
    """A hit costs nothing. After its first failure the cache is not used again in this run."""

    def __init__(
        self, inner: ModelProvider, store: CacheStore, model: str, threshold: float | None = None
    ) -> None:
        if threshold is not None and not 0 < threshold <= 1:
            raise ValueError("the cache threshold must be above 0 and at most 1")
        self._inner = inner
        self._store = store
        self._model = model
        self._threshold = threshold
        self.stats = CacheStats()

    async def complete[T: BaseModel](
        self, messages: Sequence[Message], schema: type[T]
    ) -> Completion[T]:
        text = user_text(messages)
        space = namespace(self._model, messages, schema)
        key = recording_key(messages, schema)
        unused = bool(find_injection(text)) or self.stats.errors > 0
        vector = embed(text)
        if not unused:
            hit = await self._lookup(space, key, vector, text, schema)
            if hit is not None:
                return hit
        self.stats.misses += 1
        reply = await self._inner.complete(messages, schema)
        if not unused and not self.stats.errors:
            await self._save(space, key, vector, reply)
        return reply

    async def _lookup[T: BaseModel](
        self, space: str, key: str, vector: list[float], text: str, schema: type[T]
    ) -> Completion[T] | None:
        try:
            entry = await self._store.get(space, key)
            exact = entry is not None
            if entry is None and self._threshold is not None:
                entry = best_match(vector, text, await self._store.recent(space), self._threshold)
            if entry is None:
                return None
            output = schema.model_validate(entry.output)
        except (RedisError, ValidationError, OSError) as error:
            self._failed("read", error)
            return None
        if exact:
            self.stats.exact += 1
        else:
            self.stats.similar += 1
        self.stats.saved_tokens += entry.input_tokens + entry.output_tokens
        self.stats.saved_usd += entry.cost_usd or 0.0
        return Completion(output=output, usage=FREE, model=f"cache:{entry.model}")

    async def _save[T: BaseModel](
        self, space: str, key: str, vector: list[float], reply: Completion[T]
    ) -> None:
        entry = Entry(
            vector=vector,
            output=reply.output.model_dump(mode="json"),
            model=reply.model,
            input_tokens=reply.usage.input_tokens,
            output_tokens=reply.usage.output_tokens,
            cost_usd=reply.usage.cost_usd,
        )
        try:
            await self._store.put(space, key, entry)
        except (RedisError, OSError) as error:
            self._failed("write", error)

    def _failed(self, action: str, error: Exception) -> None:
        self.stats.errors += 1
        log.warning("cache %s failed: %s", action, type(error).__name__)
