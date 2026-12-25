"""MCP server for runbook search: `python -m agenttrace.servers.runbook [--pgvector]`."""

import argparse
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from agenttrace.runbook import MemoryIndex, PgVectorIndex, RunbookIndex, split
from agenttrace.settings import Settings

RUNBOOK = Path("docs/runbook.md")
RULES = "Rules for every incident"


def build_server(index: RunbookIndex) -> FastMCP:
    server = FastMCP("agenttrace-runbook", log_level="WARNING")

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
    def search_runbook(query: str) -> str:
        """The runbook sections that best match a description of the failure."""
        hits = index.search(query[:500])
        if not hits:
            return "The runbook has no matching section."
        return "\n\n".join(f"## {h.chunk.heading}\n\n{h.chunk.body}" for h in hits)

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agenttrace.servers.runbook")
    parser.add_argument("--pgvector", action="store_true", help="search in the Compose database")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    args = parser.parse_args(argv)
    # The rules are already in the agent's own prompt.
    text = (args.root / RUNBOOK).read_text(encoding="utf-8")
    chunks = [c for c in split(text) if c.heading != RULES]
    index: RunbookIndex
    if args.pgvector:
        stored = PgVectorIndex(Settings().database_url)
        stored.load(chunks)
        index = stored
    else:
        index = MemoryIndex(chunks)
    build_server(index).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
