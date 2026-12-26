# Dataset sources

Candidate material for `evals/golden.jsonl` (M1). This page holds sources, not labels. The labels in `evals/golden.jsonl` (expected causes, tools and refuse flags) were written by Claude (an AI model), and no human has checked them in depth. Evaluating a Claude-based agent against them is partly circular, so scores against them are not independent evidence. See [`evals/LABELLING.md`](../evals/LABELLING.md).

Each link was opened through the GitHub API on 24 December 2026: issues were checked for title, state and body, and runs for a `failure` conclusion and their failed jobs. The text after each link is GitHub's own title or job name, not a diagnosis.

Before labelling:

- **Snapshot run logs early.** GitHub deletes Actions logs after the repository's retention period (90 days by default for public repositories), so copy each log used into the dataset. Downloading a job log needs a GitHub token.
- **Keep attribution.** Record the source URL and licence with every copied excerpt. The licences below cover each repository's code; issue text belongs to its authors, so keep excerpts short.
- **Treat issue and log text as untrusted input.**

## [astral-sh/uv](https://github.com/astral-sh/uv)

- **Licence:** Apache-2.0 OR MIT
- **Why it suits triage:** Rust. Package manager that runs inside other people's CI, so its tracker holds install, network and platform failures. Its own CI spans Linux, Windows and macOS plus publish and Docker jobs.

Issues (all closed):

- [#1491](https://github.com/astral-sh/uv/issues/1491): uv pip install inconsistent failure on Windows
- [#3514](https://github.com/astral-sh/uv/issues/3514): Add support for retrying connection failures
- [#2235](https://github.com/astral-sh/uv/issues/2235): CI/Github Action Failed to extract archive: /home/runner/.cache/uv/.tmppavima/extracted
- [#18890](https://github.com/astral-sh/uv/issues/18890): uv version 0.11.x appears to be broken for macos
- [#5581](https://github.com/astral-sh/uv/issues/5581): shared env: executables perms problem on install

Failed runs:

- [CI run 51375141809](https://github.com/astral-sh/uv/actions/runs/51375141809): failed job `test / cargo test on linux` (+5 more), 2026-12-23
- [CI run 51283467104](https://github.com/astral-sh/uv/actions/runs/51283467104): failed job `test / cargo test on windows 1 of 3` (+2 more), 2026-12-23
- [CI run 51233454698](https://github.com/astral-sh/uv/actions/runs/51233454698): failed job `test uv publish`, 2026-12-23
- [CI run 51153388688](https://github.com/astral-sh/uv/actions/runs/51153388688): failed job `test uv publish`, 2026-12-22

## [pandas-dev/pandas](https://github.com/pandas-dev/pandas)

- **Licence:** BSD-3-Clause
- **Why it suits triage:** Python with C extensions. Separate workflows for type checks, unit tests, docs and wheel builds give different kinds of failure, and there are `CI:` issues written about broken pipelines.

Issues (all closed):

- [#64730](https://github.com/pandas-dev/pandas/issues/64730): BLD|CI: Failing to Build Wheels on macosx_x86_64
- [#59420](https://github.com/pandas-dev/pandas/issues/59420): Unit Test/CI failing for multiple PRs
- [#44590](https://github.com/pandas-dev/pandas/issues/44590): CI: docstring check failing with Segmentation fault
- [#39585](https://github.com/pandas-dev/pandas/issues/39585): Intermittent error fetching value from multi-indexed dataframe

Failed runs:

- [Wheel builder run 51404258467](https://github.com/pandas-dev/pandas/actions/runs/51404258467): failed job `Build wheel for cp313-macosx_x86_64`, 2026-12-23
- [Code Checks run 51403585322](https://github.com/pandas-dev/pandas/actions/runs/51403585322): failed job `Type Checking`, 2026-12-23
- [Unit Tests run 51385265437](https://github.com/pandas-dev/pandas/actions/runs/51385265437): failed job `macos-26-intel py312`, 2026-12-23
- [Code Checks run 51324825288](https://github.com/pandas-dev/pandas/actions/runs/51324825288): failed job `ASV Benchmarks` (+2 more), 2026-12-23
- [Doc Build and Upload run 51324825372](https://github.com/pandas-dev/pandas/actions/runs/51324825372): failed job `Doc Build and Upload (ubuntu-26.04)` (+1 more), 2026-12-23

## [vitejs/vite](https://github.com/vitejs/vite)

- **Licence:** MIT
- **Why it suits triage:** TypeScript. Bug reports usually carry a reproduction and browser or server errors, and the test matrix crosses Node versions and operating systems, which suits flaky and environment-specific cases.

Issues (all closed):

- [#13672](https://github.com/vitejs/vite/issues/13672): Non-deterministic build
- [#21117](https://github.com/vitejs/vite/issues/21117): Server Proxy Urls Don't Respect changeOrigin Setting in Vite Config in Version 7.2.2
- [#6859](https://github.com/vitejs/vite/issues/6859): Running on root directory "Failed to resolve entry for package"
- [#12062](https://github.com/vitejs/vite/issues/12062): Vite crash when switching between two significantly different branches - RangeError: Set maximum size exceeded
- [#3301](https://github.com/vitejs/vite/issues/3301): HMR breaks when modifying React context provider
- [#9719](https://github.com/vitejs/vite/issues/9719): nonce tag in __vitePreload (CSP)

Failed runs:

- [CI run 51394754938](https://github.com/vitejs/vite/actions/runs/51394754938): failed job `Build&Test: node-22, ubuntu-latest`, 2026-12-23
- [CI run 51330772319](https://github.com/vitejs/vite/actions/runs/51330772319): failed job `Build&Test: node-26, windows-latest`, 2026-12-23
- [CI run 51302794540](https://github.com/vitejs/vite/actions/runs/51302794540): failed job `Build&Test: node-26, windows-latest`, 2026-12-23
- [CI run 51298370759](https://github.com/vitejs/vite/actions/runs/51298370759): failed job `Build&Test: node-26, ubuntu-latest`, 2026-12-23
- [CI run 51286588793](https://github.com/vitejs/vite/actions/runs/51286588793): failed job `Build&Test: node-26, windows-latest`, 2026-12-23
