# AgentTrace

An incident-triage agent that reads GitHub issues, CI logs and a runbook, then proposes a diagnosis. Changes to it are to be scored against a labelled golden dataset in CI before they can merge. The plan is in [`PLAN.md`](PLAN.md).

> **Status:** milestone M0 (skeleton) done, M1 (golden dataset) has 73 cases, **labelled by an AI model and not checked by a human**. M2 (the agent) and M3 (the eval harness and CI gate) work. First measured run: 48 of 63 cases (76%), and 5 of 10 held-out cases. The labels and the judge are unchecked, so [read what these numbers do not show](docs/evals.md#results-of-2026-12-25).

## What works

- A Python package with typed settings and a model-provider interface with a scripted fake.
- A Redis cache for model calls and Langfuse tracing, both optional. A repeated incident takes 2.3 s instead of 21.5 s (median of 20). How that was measured, and which similarity setting is safe: [`docs/cache-and-tracing.md`](docs/cache-and-tracing.md).
- A local Compose stack: Postgres with pgvector, Redis, and self-hosted Langfuse.
- CI: lint, format, types, tests and a Compose file check. It needs no model or API key.
- A list of candidate [dataset sources](docs/dataset-sources.md).
- A read-only collector, saved candidate incidents under [`evals/candidates/`](evals/candidates), a golden-file schema and validator, a [labelling guide](evals/LABELLING.md) and a [draft runbook](docs/runbook.md).
- A golden dataset, [`evals/golden.jsonl`](evals/golden.jsonl): 73 cases. **The labels were written by Claude (an AI model) and no human has checked them.** Evaluating a Claude-based agent against them is partly circular, so scores against them are not independent evidence.

- A LangGraph agent that plans, calls read-only tools on two MCP servers (GitHub, runbook) and returns a structured diagnosis. Quotes that are not in the tool output are dropped. See [`docs/agent.md`](docs/agent.md).
- An eval harness: deterministic checks, a model judge, a held-out set of 10 cases and a CI gate that replays recordings. See [`docs/evals.md`](docs/evals.md).

## What does not work yet

Human-checked labels and judge calibration, and the HTTP API.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Docker Compose 2.23 or newer.

```sh
uv sync
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest

# Diagnose a saved incident through the local `claude` command (uses your subscription)
uv run python -m agenttrace syn-inj-issue-comment

docker compose up -d --wait   # first start pulls images and runs Langfuse migrations
docker compose ps
docker compose stop           # keeps the data volumes
```

Langfuse is at <http://localhost:3100>. All ports bind to 127.0.0.1 and can be changed; see [`.env.example`](.env.example). The passwords in `compose.yaml` are throwaway local defaults, so do not expose this stack.
