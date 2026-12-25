"""Search over the runbook: one chunk per section, in memory or in pgvector."""

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Protocol

import psycopg

DIMENSIONS = 512
EMBEDDER = f"hashed-words-v1-{DIMENSIONS}"
_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Chunk:
    heading: str
    body: str


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


def split(markdown: str) -> list[Chunk]:
    """One chunk for each `## ` section. Text before the first one is skipped."""
    chunks = []
    for section in re.split(r"(?m)^## ", markdown)[1:]:
        heading, _, body = section.partition("\n")
        chunks.append(Chunk(heading.strip(), body.strip()))
    return chunks


def embed(text: str) -> list[float]:
    """Hash words and word stems into a unit vector.

    This matches shared words, not meaning. It is free, local and repeatable; a learned
    embedding can replace it behind the same function if the evals show that search is weak.
    """
    vector = [0.0] * DIMENSIONS
    for word in _WORD.findall(text.lower()):
        for feature, weight in ((word, 1.0), (f"stem:{word[:5]}", 0.5)):
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            sign = 1.0 if digest[0] & 1 else -1.0
            vector[int.from_bytes(digest[1:]) % DIMENSIONS] += sign * weight
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm else vector


class RunbookIndex(Protocol):
    def search(self, query: str, limit: int = 3) -> list[Hit]: ...


class MemoryIndex:
    def __init__(self, chunks: list[Chunk]) -> None:
        self._rows = [(chunk, embed(f"{chunk.heading}\n{chunk.body}")) for chunk in chunks]

    def search(self, query: str, limit: int = 3) -> list[Hit]:
        wanted = embed(query)
        hits = [
            Hit(chunk, sum(a * b for a, b in zip(wanted, vector, strict=True)))
            for chunk, vector in self._rows
        ]
        return sorted(hits, key=lambda h: (-h.score, h.chunk.heading))[:limit]


def _literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vector) + "]"


class PgVectorIndex:
    """The same search in Postgres. Needs the `vector` extension, which Compose enables."""

    def __init__(self, database_url: str) -> None:
        self._url = database_url

    def load(self, chunks: list[Chunk]) -> None:
        """Replace the stored runbook in one transaction."""
        with psycopg.connect(self._url, connect_timeout=5) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS runbook_chunks ("
                "heading text PRIMARY KEY, body text NOT NULL, embedder text NOT NULL, "
                "embedding vector NOT NULL)"
            )
            connection.execute("DELETE FROM runbook_chunks")
            for chunk in chunks:
                connection.execute(
                    "INSERT INTO runbook_chunks (heading, body, embedder, embedding) "
                    "VALUES (%s, %s, %s, %s::vector)",
                    (
                        chunk.heading,
                        chunk.body,
                        EMBEDDER,
                        _literal(embed(f"{chunk.heading}\n{chunk.body}")),
                    ),
                )

    def search(self, query: str, limit: int = 3) -> list[Hit]:
        with psycopg.connect(self._url, connect_timeout=5) as connection:
            rows = connection.execute(
                # `<#>` is the negative inner product. All vectors have length one.
                "SELECT heading, body, -(embedding <#> %(q)s::vector) AS score "
                "FROM runbook_chunks WHERE embedder = %(embedder)s "
                "ORDER BY embedding <#> %(q)s::vector, heading LIMIT %(limit)s",
                {"q": _literal(embed(query)), "embedder": EMBEDDER, "limit": limit},
            ).fetchall()
        return [Hit(Chunk(heading, body), float(score)) for heading, body, score in rows]
