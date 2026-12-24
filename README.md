# AgentTrace

An incident-triage agent that reads GitHub issues, CI logs and a runbook, then proposes a diagnosis. Every change to it will be scored against a labelled golden dataset in CI before it can merge. The plan is in [`PLAN.md`](PLAN.md).

> **Status:** milestone M0 (skeleton) done, M1 (golden dataset) has 73 cases, **labelled by an AI model and not checked by a human**. **There is no agent yet.**

## What works

- A Python package with typed settings and a model-provider interface with a scripted fake.
- A local Compose stack: Postgres with pgvector, Redis, and self-hosted Langfuse.
- CI: lint, format, types, tests and a Compose file check. It needs no model or API key.
- A list of candidate [dataset sources](docs/dataset-sources.md).
- A read-only collector, saved candidate incidents under [`evals/candidates/`](evals/candidates), a golden-file schema and validator, a [labelling guide](evals/LABELLING.md) and a [draft runbook](docs/runbook.md).
- A golden dataset, [`evals/golden.jsonl`](evals/golden.jsonl): 73 cases. **The labels were written by Claude (an AI model) and no human has checked them.** Evaluating a Claude-based agent against them is partly circular, so scores against them are not independent evidence.

## What does not work yet

The agent, the two MCP servers, guardrails, human-checked labels, evals, the CI eval gate, tracing, the semantic cache, the HTTP API, and any live model provider. No metric has been measured.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Docker Compose 2.23 or newer.

```sh
uv sync
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest

docker compose up -d --wait   # first start pulls images and runs Langfuse migrations
docker compose ps
docker compose stop           # keeps the data volumes
```

Langfuse is at <http://localhost:3100>. All ports bind to 127.0.0.1 and can be changed; see [`.env.example`](.env.example). The passwords in `compose.yaml` are throwaway local defaults, so do not expose this stack.
