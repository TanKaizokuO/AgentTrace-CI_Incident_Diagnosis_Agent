# AgentTrace

An incident-triage agent that reads GitHub issues, CI logs and a runbook, then proposes a diagnosis. Every change to it is scored against a labelled golden dataset in CI before it can merge.

> **Status:** in development (started 2 Oct 2026). The build plan is in [`PLAN.md`](PLAN.md).

## Features (planned)

- **LangGraph agent:** router, tool nodes and a synthesizer, with capped tool rounds and timeouts plus retries on every tool call
- **Two MCP servers:** GitHub (issues, CI logs) and a runbook store (pgvector search)
- **Guardrails:** Pydantic-validated structured output, a per-run token and ₹ budget, a prompt-injection check on tool outputs
- **Evals:** a golden set of 50+ labelled incidents (including adversarial and should-refuse cases), deterministic checks plus a calibrated LLM judge
- **CI gate:** a PR that lowers the eval pass rate fails, and the results are posted as a PR comment
- **Tracing and cost:** Langfuse traces per node; a Redis semantic cache measured before and after

## Stack

Python · FastAPI · LangGraph · Claude / OpenAI SDK · MCP SDK · PostgreSQL + pgvector · Redis · Langfuse · DeepEval / Ragas · Docker · GitHub Actions · Relay (background runs)

## Results

| Metric | Value |
|---|---|
| Eval pass rate (N scenarios) | not measured yet |
| Judge-to-human agreement | not measured yet |
| p95 run latency | not measured yet |
| Cost per 100 runs (before → after cache) | not measured yet |
