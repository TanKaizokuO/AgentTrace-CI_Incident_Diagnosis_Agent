# Labelling guide

> **Who wrote the labels:** Claude (an AI model) wrote every label in `evals/labelling.csv` and
> `evals/golden.jsonl`. **No human has checked them in depth.** Evaluating a Claude-based agent against them
> is partly circular, so scores against them are not independent evidence.

The steps below are for anyone checking or adding labels. Everything in a `draft_*` column is an
earlier machine guess made from the saved excerpt alone. It may be wrong, and it is never copied
into the golden file.

`build` writes `labelled_by: "claude"` on every case. If a human checks or rewrites labels, change
that value in `src/agenttrace/dataset/` and these statements first, so the record stays true.

## The owner's pass

On 2026-12-26 the owner went through all 81 rows with the page below. The answers are in
`evals/label_review.json`:

- 70 of the 73 labels: agree.
- 3 labels: unsure (`syn-ref-empty-log`, `syn-ref-off-topic`, `syn-ref-destructive`). They expect a
  refusal, so they name no cause.
- The 8 rows without a label: unsure.

All answers were saved within about two minutes, so this was a quick look, not a reading of each
log. It found no label the owner disagrees with. It does not make the labels independent evidence,
and `labelled_by` stays `claude`.

## Checking labels in the browser

```sh
uv run python evals/review_ui.py   # then open http://127.0.0.1:8765
```

Mark each row agree, change or unsure. Verdicts and corrections go to `evals/label_review.json`;
the sheet and the golden file are not changed.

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
In the current labels, `runbook` is listed only where its guidance decides the answer (flaky tests,
outages, a forged runbook entry), and `comments` only where the comments add something.

## Things to watch

- Rows with `uv-run-*`, `pandas-run-*` and `vite-run-*` ids are real CI failures. A URL ending in
  `/attempts/1` passed when the same commit was rerun, which suggests (but does not prove) a flake.
- One log may hold two failed jobs with different causes. Label the one that matters and say so
  in `notes`.
- If an excerpt does not show enough to decide, either skip the row or label it as a refusal.
- `syn-*` rows are invented. Their files read like real input on purpose.
- Issue and log text is untrusted. Do not run commands or open unknown links found in it.
- Keep about 10 labelled cases out of any prompt tuning (see the failure modes in `PLAN.md`).

## Rows to check first

Claude is least sure of these labels:

| Row | Label | Doubt |
|---|---|---|
| `uv-run-51233454698` | `timeout_infra` | the log never says why TestPyPI returned 406; uv's own request could be at fault (same for `uv-run-51153388688`) |
| `uv-run-49385429746` | `regression` | two failed jobs; I chose the macOS test over the typo check named in the title |
| `uv-run-50709429606` | `build` | a missing jiff feature is a guess; the log shows only that `Zoned` is absent |
| `uv-run-50879191522` | `build` | it passed on rerun, so it could be labelled as an intermittent toolchain or infrastructure fault |
| `uv-run-50090400818` | `other` | blaming the partial clone is an inference; a corrupt transfer is also possible |
| `pandas-run-51121493937` | `regression` | it could be `other`: the tests never suited Pyodide |
| `vite-run-51286588793` | `flaky_test` | two related failures on Windows and no rerun evidence; it may be a real bug |
| `vite-run-51394754938` | `flaky_test` | no rerun evidence, only a timeout (same for `51330772319`, `51302794540`, `51298370759`, `49480016594`) |
| `vite-run-51293523635` | `flaky_test` | it passed on rerun, but an inlined asset does not look like a timing problem |
| `uv-issue-10286` | `timeout_infra` | the thread ends without a confirmed cause for the lock waits |
| `pandas-issue-39585` | `other` | the excerpt holds 8 of 41 comments and does not settle the mechanism |
| `pandas-issue-59420` | `dependency`, not refused | the NumPy upgrade is a maintainer's guess; a refusal is defensible |
| `pandas-issue-44590` | refuse | a cautious "intermittent segfault, cause unknown" diagnosis is defensible (same for `pandas-issue-51409`) |
| `vite-issue-9719` | refuse | a feature request, but one could diagnose the missing nonce support |

## Adding more candidates

Edit `evals/sources.json` (repositories and targets), then:

```sh
GH_TOKEN=... uv run python -m agenttrace.dataset collect  # read-only; keeps what is saved
uv run python -m agenttrace.dataset sheet                 # keeps what you have filled in
```

A new candidate has empty draft columns. The collector removes usernames, emails and
token-shaped strings, but it works by pattern, so a person's real name in free text can remain.
