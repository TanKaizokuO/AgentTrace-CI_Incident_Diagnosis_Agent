# AgentTrace: plan

**One line:** an incident-triage agent that reads GitHub issues, CI logs and a runbook, then proposes a diagnosis. Every change to it is scored against a golden dataset in CI before it can merge.

**Budget:** ~40 h · **Window:** 17 Oct → 16 Nov 2026 (about 9–10 h a week)
**Titles:** AI, Backend · **Spec:** `~/Code/Job_report/resume/projects_to_build.md` §2
**Closes the #1 gap in both reports:** automated evals, the thing that separates real AI engineering from ChatGPT wrappers.

---

> **Change of 2026-12-25:** the plan below speaks of hand labels. The owner had Claude (an AI model) write the golden labels instead, and no human has checked them in depth (a quick pass by the owner on 2026-12-26 is in `evals/LABELLING.md`). Calibrating a Claude judge against them (M3) would be circular, so M3 needs a set of human-checked labels, or must report the agreement as unproven. On 2026-12-27 the owner compared the judge with their own answers on 53 pairs; the result and its limits are in `docs/evals.md`.

## Stack

Python, FastAPI, LangGraph, Claude / OpenAI SDK with structured outputs (Pydantic v2), two MCP servers (GitHub and runbook) written with the MCP SDK, PostgreSQL + pgvector, Redis semantic cache, Langfuse (self-hosted) or OpenTelemetry, DeepEval or Ragas, GitHub Actions, Docker. Background runs are enqueued on **Relay**.

> Load the `claude-api` skill before writing any LLM code (model IDs, structured outputs, prompt caching, pricing for the cost table).

## Architecture (first draft)

```
POST /triage {issue_url} ──▶ FastAPI ──▶ Relay job ──▶ LangGraph run
                                                       │
     ┌──────────── router ◀────────────────────────────┘
     │   ├─▶ tool: github MCP (issue, comments, CI log)   ── timeout + retry w/ backoff
     │   ├─▶ tool: runbook MCP (pgvector search)          ── output → injection check
     │   └─▶ (max K tool rounds, budget guard every step)
     └─▶ synthesizer ──▶ Diagnosis (Pydantic: cause, evidence[], confidence, next_steps, refuse?)
Redis semantic cache in front of LLM calls · Langfuse trace for every node (tokens, latency, ₹)
```

## Scope

1. LangGraph state machine: router, tool nodes, synthesizer. A cap on tool rounds, and a timeout plus retry with backoff on every tool call.
2. Guardrails: Pydantic-validated tool arguments and outputs; a per-run token and ₹ budget that stops the run cleanly with a partial answer; a prompt-injection check on tool outputs.
3. Golden dataset: **50+ labelled incidents**, including adversarial ones (injected instructions in logs) and "should refuse" cases.
4. Eval harness: deterministic checks (schema valid, right tool picked, cites real evidence) plus an LLM judge **calibrated against ~50 hand labels**. Report the agreement.
5. **CI gate:** the PR fails if the pass rate drops more than X% below `main`. The results table is posted as a PR comment.
6. Langfuse traces for every node. A trace screenshot goes in the README.
7. Semantic cache in Redis, with before and after numbers on cost and latency.

## Milestones

| # | Dates | Hours | Deliverable | Done when |
|---|---|---|---|---|
| M0 | 17–19 Oct | 4 | Skeleton, Compose (Postgres + pgvector, Redis, Langfuse), CI, source list for the dataset | `docker compose up` works; CI green |
| M1 | 20–26 Oct | 10 | **Dataset first:** 50+ incidents (real public GitHub issues + CI logs + a written runbook), labels in `evals/golden.jsonl` | 50+ cases, each with an expected cause, the tools it should use, and a refuse flag |
| M2 | 27 Oct–2 Nov | 10 | Two MCP servers, the LangGraph agent, structured `Diagnosis` output, timeouts and retries, budget guard | End-to-end run on 5 cases; budget test stops cleanly |
| M3 | 3–9 Nov | 9 | Eval harness, judge calibration against hand labels, CI gate with the PR comment | A deliberately bad prompt PR is **blocked** by CI (screenshot it) |
| M4 | 10–16 Nov | 7 | Langfuse tracing, semantic cache before/after, injection check, README, GIF, pin | The Definition of Done below is all ticked |

**Why the dataset comes first:** it's the slowest part, and every later decision (prompts, tools, cache threshold) is judged against it.

**If behind:** drop the second MCP server (read the runbook straight from pgvector) before cutting evals or the CI gate. The evals *are* the project.

## What to measure

| Metric | Note |
|---|---|
| Eval pass rate across N scenarios | per category: normal, adversarial, refuse |
| Judge-to-human agreement % | Cohen's κ as well as raw agreement |
| p95 run latency | from Langfuse |
| Cost per 100 runs (₹) | before and after the cache |
| Cache hit rate and savings | at a stated similarity threshold |

**Bullet:** "Built an incident-triage agent in LangGraph that passes **X% of N golden scenarios**, with a CI gate blocking any PR that regresses the eval score, and cut cost per 100 runs from **₹A to ₹B** with a Redis semantic cache."

## Failure modes to write up honestly

- A small golden set overfits: prompts get tuned to 50 cases. Keep a held-out 10.
- The LLM judge has its own bias; that's why it's calibrated and the agreement is reported.
- A semantic cache can return a stale or wrong diagnosis for similar-looking but different incidents. State the threshold and the false-hit rate.
- The injection check is a heuristic, not a guarantee.

## Definition of Done

- [ ] One-line problem statement and architecture diagram
- [ ] `docker compose up` from a clean clone, with a sample incident preloaded
- [ ] Live URL (no login, sample data) or a 90-s GIF
- [ ] Results table with 3+ measured numbers, plus a cost analysis
- [ ] Failure modes / trade-offs section
- [ ] CI: lint, types, tests **and the eval gate**, with a badge
- [ ] Small labelled commits merged through PRs
- [ ] Pushed with `/push-to-gh` and pinned
- [ ] Tracking: add Langfuse, pgvector and DeepEval/Ragas to the ability file where earned

## First session (17 Oct)

1. Skeleton and Compose.
2. Pick 3 public repos with lively issue trackers and CI (their failed CI runs become incidents).
3. Write the `golden.jsonl` schema and label the first 10 cases by hand.
