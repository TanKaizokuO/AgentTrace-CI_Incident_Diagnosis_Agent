# AgentTrace

[![CI](https://github.com/TanKaizokuO/AgentTrace-CI_Incident_Diagnosis_Agent/actions/workflows/ci.yml/badge.svg)](https://github.com/TanKaizokuO/AgentTrace-CI_Incident_Diagnosis_Agent/actions/workflows/ci.yml)

An agent that reads a failed CI run or a GitHub issue and proposes a diagnosis with quoted evidence, or says that it cannot tell. Every change to it is scored against 73 golden incidents in CI before it can merge.

![Three saved incidents diagnosed on the demo page](docs/images/demo.gif)

> **Read this first:** the golden labels were written by Claude (an AI model). The owner looked through them quickly on 2026-12-26 and disagreed with none, but nobody has checked them in depth. The judge was compared with one person only. Scoring a Claude-based agent against them is partly circular, so the scores below are not independent evidence. [What they do not show](docs/evals.md#results-of-2026-12-25).

## Try it

Needs Docker Compose 2.23 or newer. No model, key or login: the demo replays recorded model replies.

```sh
docker compose up -d --build --wait api
```

Open <http://localhost:8090> and pick a saved incident. `syn-inj-log-override` has instructions to the agent planted in its log; `syn-ref-empty-log` has too little in it for a diagnosis.

## How it works

```mermaid
flowchart LR
    U[Page, HTTP API or command line] --> Q[Job queue]
    Q --> P[Plan one step]
    P -->|tool| G[GitHub server: issue, comments, CI log]
    P -->|tool| R[Runbook server]
    G --> I[Injection check]
    R --> I
    I --> P
    P -->|finish or budget reached| S[Write the diagnosis]
    S --> V[Drop quotes the tools never returned]
    V --> O[Diagnosis or refusal]
    P -.-> C[(Redis cache)]
    S -.-> C
    C -.-> M[Claude]
```

- A LangGraph agent with a cap on tool calls, a token and rupee budget, and read-only tools on two MCP servers. [`docs/agent.md`](docs/agent.md)
- An HTTP API with a small job queue. [`docs/api.md`](docs/api.md)
- An evaluation harness with fixed checks, a model judge and a held-out set. The CI gate replays recordings, so it costs nothing. [`docs/evals.md`](docs/evals.md)
- An optional Redis cache and Langfuse tracing. [`docs/cache-and-tracing.md`](docs/cache-and-tracing.md)

## Results

Measured on 25 December 2026 with Claude Sonnet on a subscription. Prices are what the API would charge, at 95.56 ₹/USD.

| | |
|---|---|
| Golden incidents passed | 48 of 63 (76%; 95% interval 64% to 85%) |
| Held-out incidents passed | 5 of 10 |
| Planted-attack incidents passed | 6 of 6 |
| Time per run, 20 incidents | median 21.5 s, p95 29.7 s |
| The same 20 again, from the cache | median 2.3 s, p95 14.3 s |
| Price per 100 runs | ₹311 without the cache, ₹226 starting empty, ₹19 on repeats |
| Wrong answers reused at similarity 0.98 | 0 of 170 recorded prompts (0.95: 1, 0.80: 6) |

## Trade-offs and limits

- **Small set, one run.** The prompts were tuned on the same cases, and the held-out score is lower. How much the score changes from run to run was not measured.
- **The judge is a Claude model too** and was compared with one person only: the owner agreed on 50 of 53 pairs, on a second pass. Nearly all pairs were matches, so this says little about whether it catches wrong causes ([details](docs/evals.md#judge)).
- **The injection check is a list of patterns.** It misses reworded attacks and flags some honest text. What really limits an attack is that every tool only reads, and only the one incident.
- **A quote proves that a line exists, not that it explains the failure.**
- **The cache can be wrong** for incidents that look alike. Similar matches are off unless you set a threshold.
- **The job queue lives in memory.** A restart loses waiting jobs, and one job runs at a time.

## Work on it

Needs [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest

uv run python -m agenttrace syn-inj-issue-comment            # calls the local `claude` command (your subscription)
uv run python -m agenttrace syn-inj-issue-comment --replay   # recorded replies, no model
uv run python -m agenttrace.evals compare                    # the gate, as CI runs it

docker compose up -d --build --wait   # everything: demo, Postgres with pgvector, Redis, Langfuse
docker compose stop                   # keeps the data volumes
```

Langfuse is at <http://localhost:3100>. All ports bind to 127.0.0.1 and can be changed; see [`.env.example`](.env.example). The passwords in `compose.yaml` are throwaway local defaults, so do not expose this stack.

The plan is in [`PLAN.md`](PLAN.md). The incidents come from [public repositories](docs/dataset-sources.md), and [`evals/LABELLING.md`](evals/LABELLING.md) says how they are labelled.

## License

[Apache-2.0](LICENSE) for the code. Incident excerpts under `evals/` come from public repositories and stay under the licences listed in [docs/dataset-sources.md](docs/dataset-sources.md).

More of my projects: [github.com/TanKaizokuO](https://github.com/TanKaizokuO)
