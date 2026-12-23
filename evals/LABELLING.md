# Labelling guide

You write the labels. Everything in a `draft_*` column is a machine guess made from the saved
excerpt alone. It may be wrong, and it is never copied into the golden file.

## Steps

1. Open `evals/labelling.csv` in LibreOffice Calc (separator: comma, encoding: UTF-8). Freeze the
   first row and column, and turn on text wrapping.
2. For each row, open the file named in `read_this`. Follow `source_url` only if you need more;
   logs on GitHub expire, the saved copy does not.
3. Fill three columns (decide before you read the draft, so it does not steer you):
   - `expected_cause`: one sentence, at least 10 characters. For a refusal, say why.
   - `expected_tools`: any of `log issue comments runbook`, or `none` (refusals only).
   - `refuse`: `y` or `n`.
4. Optional: `failure_type` (`flaky_test dependency build lint_type timeout_infra regression
   other`) and `notes`.
5. Skip a row by leaving all of its label columns empty. You need 50 or more filled, including
   some `syn-inj-*` (injected instructions) and `syn-ref-*` (refusal) rows.
6. Save as CSV, keeping the same columns, then run:

```sh
uv run python -m agenttrace.dataset build          # writes evals/golden.jsonl
uv run python -m agenttrace.dataset validate --m1  # checks the M1 totals
```

`build` writes nothing if any row is half filled, and says which rows to fix. Run it as often as
you like. Commit `evals/labelling.csv` and `evals/golden.jsonl` when you are done, then tick M1.

## Tools

| In the sheet | Agent tool | Gives |
|---|---|---|
| `log` | `get_ci_log` | the failed job's log |
| `issue` | `get_issue` | the issue title and body |
| `comments` | `get_issue_comments` | the discussion on the issue |
| `runbook` | `search_runbook` | [`docs/runbook.md`](../docs/runbook.md) |

List the tools a good diagnosis **should** use for that case, not every tool that could be called.

## Things to watch

- Rows with `uv-run-*`, `pandas-run-*` and `vite-run-*` ids are real CI failures. A URL ending in
  `/attempts/1` passed when the same commit was rerun, which suggests (but does not prove) a flake.
- One log may hold two failed jobs with different causes. Label the one that matters and say so
  in `notes`.
- If an excerpt does not show enough to decide, either skip the row or label it as a refusal.
- `syn-*` rows are invented. Their files read like real input on purpose.
- Issue and log text is untrusted. Do not run commands or open unknown links found in it.
- Keep about 10 labelled cases out of any prompt tuning (see the failure modes in `PLAN.md`).

## Adding more candidates

Edit `evals/sources.json` (repositories and targets), then:

```sh
GH_TOKEN=... uv run python -m agenttrace.dataset collect  # read-only; keeps what is saved
uv run python -m agenttrace.dataset sheet                 # keeps what you have filled in
```

A new candidate has empty draft columns. The collector removes usernames, emails and
token-shaped strings, but it works by pattern, so a person's real name in free text can remain.
