"""MCP server for issues and CI logs: `python -m agenttrace.servers.github [--live]`."""

import argparse
import os
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from agenttrace.dataset.github import GitHubReader
from agenttrace.incidents import IncidentSource, LiveIncidents, RecordedIncidents

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False)


def build_server(source: IncidentSource) -> FastMCP:
    # Standard output carries the protocol, so only warnings are logged (to standard error).
    server = FastMCP("agenttrace-github", log_level="WARNING")

    @server.tool(annotations=READ_ONLY)
    def get_issue(ref: str) -> str:
        """Title, state and body of the incident's GitHub issue."""
        return source.issue(ref)

    @server.tool(annotations=READ_ONLY)
    def get_issue_comments(ref: str) -> str:
        """The first comments on the incident's GitHub issue."""
        return source.comments(ref)

    @server.tool(annotations=READ_ONLY)
    def get_ci_log(ref: str) -> str:
        """The part of the failed CI job's log around the failure."""
        return source.ci_log(ref)

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agenttrace.servers.github")
    parser.add_argument("--live", action="store_true", help="read the GitHub API (needs GH_TOKEN)")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    args = parser.parse_args(argv)
    source: IncidentSource
    if args.live:
        token = os.environ.get("GH_TOKEN")
        if not token:
            print("Set GH_TOKEN to a token that can read public repositories.", file=sys.stderr)
            return 2
        source = LiveIncidents(GitHubReader(token))
    else:
        source = RecordedIncidents(args.root)
    build_server(source).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
