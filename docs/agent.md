# The agent

```
plan ──► act (one MCP tool) ──► plan … ──► synthesize ──► verify ──► result
```

- **plan** asks the model for one step: a tool, or finish. It ends after `max_tool_rounds` calls or when a call is repeated.
- **act** runs the tool. The program supplies the incident reference; the model chooses only the tool and, for the runbook, the search words.
- **synthesize** asks for a `Diagnosis`: cause, failure type, quoted evidence, confidence, next steps, or a refusal with its reason.
- **verify** drops every quote that is not in that tool's output. A diagnosis with no quote left is not returned.

## Tools

| Server | Tools | Reads |
|---|---|---|
| `agenttrace.servers.github` | `get_issue`, `get_issue_comments`, `get_ci_log` | saved candidates, or GitHub with `--live` (GET only) |
| `agenttrace.servers.runbook` | `search_runbook` | `docs/runbook.md` in memory, or pgvector with `--pgvector` |

Saved incidents are served under hashed names, because the dataset ids say which cases are traps. The servers never read `evals/golden.jsonl`.

A tool call has a time limit and is retried with growing waits after a timeout or a lost connection. An error answer, such as "no CI log", is passed to the model and not retried.

## Budget

Before each model call the budget guard estimates its size and refuses it if it may not fit. While planning it also reserves room for the final answer, so a run that hits the limit usually still gives a diagnosis, marked `partial` with the reason. A reply longer than the reserved 1,500 tokens can still pass the limit once.

## Model providers

- `ClaudeCodeProvider` runs the local `claude` command with no tools and an allowlisted environment, so an API key in the shell is never used. The cost it reports is the equivalent API price, not a charge.
- `--record` saves replies in `evals/recordings/<model>/<incident>/`; `--replay` answers from them without a model. The key covers the prompt and the schema, so changing either needs a new recording.

## Known limits

- The injection check is a list of patterns. It misses reworded attacks and can flag honest text. The real limits on an attack are read-only tools and the fixed incident reference.
- `verify` proves that a quote exists, not that it supports the cause.
- Runbook search matches shared words, not meaning.
