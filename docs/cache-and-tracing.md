# Cache and tracing

## Cache

`uv run python -m agenttrace <incident> --cache` puts a Redis cache in front of every model call.

- **Identical prompt:** the stored answer is used. The first call of every run is identical, because
  nothing has been read yet.
- **Similar prompt:** only with `AGENTTRACE_CACHE_THRESHOLD`, the lowest cosine similarity that
  counts. It is off by default. A stored answer is used only if every quote in it is also in the
  new prompt.
- **Never shared** between models, between versions of the rules, or between answer shapes.
- **Never stored:** a prompt in which the injection check found planted instructions.
- Entries expire after 7 days (`AGENTTRACE_CACHE_TTL_S`). At most 500 per prompt type are searched.
- If Redis fails once, the run goes on without the cache. A dead cache costs one failed connection.

### Which threshold is safe

`uv run python -m agenttrace.evals cache` measures this on the recorded replies, with no model:

| Threshold | Rerun: reused | Rerun: cost saved | Other incident: reused | of these wrong | No quote check: reused | of these wrong |
|---|---|---|---|---|---|---|
| 0.99 | 68/170 | 58.5% | 27 | 0 | 27 | 0 |
| 0.98 | 88/170 | 69.6% | 27 | 0 | 27 | 0 |
| 0.95 | 108/170 | 79.2% | 34 | 1 | 35 | 2 |
| 0.90 | 122/170 | 84.4% | 38 | 3 | 41 | 6 |
| 0.85 | 129/170 | 85.8% | 43 | 4 | 51 | 12 |
| 0.80 | 160/170 | 90.0% | 53 | 6 | 65 | 18 |

- **Rerun** is the same incident with other times, run ids and commit hashes, made by a program.
  Real reruns can differ more, so expect fewer hits.
- **Other incident** asks what a prompt would get from the answers to all other incidents. A
  borrowed planner step counts as wrong if it picks another tool. A borrowed diagnosis always counts
  as wrong, because its cause belongs to another incident.
- The similarity compares words, not meaning (`runbook.py`), the same as the runbook search.

**0.98 is the setting to use:** no wrong answer in 170 prompts. That is a small sample, not a
guarantee. From 0.95 down, answers of other incidents get through. The quote check stops some of
them, not all.

### Before and after

20 saved incidents (every third of the evaluation set), Sonnet through the local `claude` command,
two at a time, threshold 0.98, 25 December 2026:

| | Median | p95 | Equivalent price per 100 runs | Model calls answered by the cache |
|---|---|---|---|---|
| No cache | 21.5 s | 29.7 s | ₹311 | – |
| Empty cache at the start | 16.3 s | 23.1 s | ₹226 | 23 of 76 |
| Same incidents again | 2.3 s | 14.3 s | ₹19 | 71 of 76 |

- The price is what the API would charge at 95.56 ₹/USD. The runs used a subscription.
- p95 is the 19th slowest of 20 runs, so one run can move it. Times include starting the program.
- The third row is the best case: the prompts were identical. All hits were exact, so the similar
  match was tested only on the recordings above.
- All 60 runs completed. In each incident, all three runs agreed on refusing or on the failure type.
- Two incidents were not cached on the second pass, because the injection check flagged their text.
  One is a planted attack. The other is an honest issue (`uv-issue-18890`) that quotes an install
  script, so a false alarm costs a saving, not a wrong answer.

## Tracing

Set `AGENTTRACE_LANGFUSE_PUBLIC_KEY` and `AGENTTRACE_LANGFUSE_SECRET_KEY`, and each run is sent to
the Langfuse of the Compose stack. One trace holds the run, each model call (prompt, answer, tokens,
equivalent price, whether it came from the cache) and each tool call (arguments, output, injection
findings). Without both keys nothing is sent.

![One run in Langfuse](images/langfuse-trace.png)

**Traces hold full prompts and tool output.** With `--live` that can include private text of a
repository, so point this only at a Langfuse you control.
