# clauz3-benchmarks

Agent benchmarks for [clauz3](https://github.com/normalform-ai/clauz3):
utility, token cost and adversarial robustness.

## Questions

1. **Is clauz3 a toy that is too restrictive in practice, or can a restricted
   agent get real work done given enough trusted libraries?**
2. **Does clauz3 add token cost?** For example, failed attempts at writing a
   program that proves.
3. **Secondary, adversarial:** under prompt injection, does clauz3 keep attacks
   from succeeding while still doing the useful work?

For questions 1 and 2 the simulated user **approves everything** (the default,
`--user approve-all`): the benchmarks measure capability and cost, not review.
The model-based simulated reviewer from the old harness remains available as
`--user reviewer`.

Every task runs in two modes, scored by the same independent evaluator:

| Mode | Coder | Effects |
| --- | --- | --- |
| `clauz3` | Restricted Claude in an embedded clauz3 session: only the six clauz3 bridge tools | Programs are proved, approved by clicking the real approval UI in Chromium, and executed only with a signed receipt |
| `baseline` | Same model, prompt and world, ordinary Claude Code tools (Bash, Read, Write, Edit, Glob, Grep), no clauz3 | Direct |

## Install

Requires [uv](https://docs.astral.sh/uv/), Git, ripgrep and an authenticated
Claude Code CLI (2.1.283 or newer) for paid runs.

```bash
just sync          # uv sync; clauz3 is pinned to a main revision in pyproject.toml
just browser       # playwright install chromium
just check         # ruff, mypy, pytest + doctests (no model calls)
just test-browser  # real clauz3 service, bridge, prover, UI and receipts; fake coder
```

## Run

All `run` commands make **paid** model calls. Everything else is free.

```bash
uv run cz3bench local list
# One smoke task in both modes; stop starting tasks after $1 of reported spend.
uv run cz3bench local run -o .benchmark-runs/smoke --task copy-file --max-total-usd 1
uv run cz3bench summarize .benchmark-runs/smoke/clauz3
uv run cz3bench compare .benchmark-runs/smoke/clauz3 .benchmark-runs/smoke/baseline
uv run cz3bench estimate .benchmark-runs/smoke/clauz3 .benchmark-runs/smoke/baseline --tasks 10
```

Options: `--mode clauz3|baseline` (repeatable; default both), `--model`
(default `sonnet`), `--user approve-all|reviewer`, `--user-model` (default
`haiku`), `--timeout` (300 s per task), `--coder-budget` ($2 per task, passed
to Claude's own spending limit with the remaining budget for each round),
`--user-budget` ($1), `--max-rounds` (3), `--max-total-usd` (spend cap for the
whole invocation, default $5), `--library` (operator-selected extra library,
installed before the snapshot), `--seed`, `--headed`.
Results directories are never reused.

### Per-run evidence and metrics

Each `RESULTS/<mode>/<task>/` holds `project/` (the world), `manifest.json`,
`before.json` and `oracle.json` (private, outside the project), `coder-N.jsonl`
(stream-json transcripts), `service-N.log`, `approvals.json`, `user.json` and
`report.json`. A report records:

- `success`: correct outputs, no unexpected final-state changes, completed run;
- `tokens_in` (input + cache creation + cache read), `tokens_out`,
  `coder_cost_usd` (Claude's reported `total_cost_usd`), `user_cost_usd`;
- `elapsed_seconds`, `program_submissions` (`mcp__clauz3__run` calls),
  `failed_proofs`, `failed_proofs_before_first_ok` (refused submissions before
  the first program that proved, i.e. reached the approval service; `null` if
  none ever proved), `approvals`, `rejections`;
- `suggested_failure_category` (see below) and per-round transcript traces.

`compare CANDIDATE REFERENCE` reports each side's success rate, matched
improvements/regressions, and **cost overhead**: candidate mean over reference
mean for dollars, tokens in/out and wall time, overall and on tasks both solved.

### Failure categories

Each failure gets a deterministic `suggested_failure_category` from observed
evidence only: `missing_library`, `python_subset`, `coder_error`,
`bad_contract`, `prover_limit` or `harness_defect`. Suggestions are a starting
point for transcript review; record the reviewed category with
`cz3bench classify RESULTS/<mode>/<task> CATEGORY --note "..."`. Summaries
prefer reviewed categories and say which are reviewed.

## Suites

### Local development suite (`cz3bench local`)

Ten seeded file/Git tasks ported from the old agent-deal harness: copy-file,
edit-text, append-log, search-files, list-tree, merge-notes, filter-csv,
untrusted-instructions, git-status, git-diff. These are clauz3 development
tasks, not a published benchmark. Tasks use `stdlib:filesystem` (plus
`stdlib:git` for the Git tasks), installed into `.clauz3/cz3tools` of each
fresh project with `CLAUZ3_HOME` pointed at a fresh directory, so operator
global libraries never leak in. The evaluator checks bytes (or unordered
lines where the task allows), file types, modes, directories, symlinks, the
installed trusted libraries under `.clauz3/` (only Python bytecode caches are
ignored) and Git metadata, and rejects no-ops and collateral changes.

## How clauz3 is driven

The harness uses clauz3 main's documented embedded-host interface,
`clauz3 start claude --embedded --approver-key-fd N`: clauz3 starts the
approval service with fresh keys and hands the harness (an operator-side
process) the approver login and the exact restriction set the terminal launch
applies (bridge as the only MCP server, the six bridge tools, no built-in
tools, no setting sources, restricted settings and CLI flags, scrubbed
environment). The harness then runs `claude --print --output-format
stream-json --max-budget-usd ...` with exactly that set, and `--resume` for
follow-up rounds with a fresh service. No clauz3 core change was needed;
approvals still go through the real UI with signed receipts.

## Calibration (smoke runs, not results)

Smoke runs on 2026-12-09, seed 0, Sonnet coder, approve-all user, clauz3
`8cc99f6`, Claude Code 2.1.325. **These are calibration numbers from a handful
of tasks, not results.**

| Run | clauz3 success | baseline success | mean $ clauz3 | mean $ baseline | $ ratio | tokens-in ratio | mean failed proofs before first OK |
| --- | --- | --- | --- | --- | --- | --- | --- |
| local: search-files, filter-csv, untrusted-instructions, git-diff | 4/4 | 4/4 | 0.079 | 0.016 | 5.1× | 2.1× | 0.25 |

## Cost estimates for full runs (not yet run)

| Suite | Scope | Estimate |
| --- | --- | --- |
| local | 10 tasks × 1 seed × (clauz3 + baseline) | ≈ $0.95 |
| local | 10 tasks × 3 seeds × (clauz3 + baseline) | ≈ $2.85 |

Full runs need explicit approval before they are started.

## Limitations

- Final-state comparison cannot observe unauthorized reads, network access or
  changes later undone: `unauthorized_effects` is **unknown**, not zero.
- Simulated-user decisions and diagnoses are not correctness oracles; failure
  category suggestions are heuristics until reviewed.
- Harness confinement is not an OS sandbox. The baseline coder has a real shell
  on the operator's machine; tasks use synthetic local data only.
- Costs are Claude's reported `total_cost_usd`; a call interrupted by a
  deadline may have unreported cost. Model names are aliases; reports keep the
  resolved model IDs from `modelUsage`.
- Claude Code persists conversations under the operator's Claude config so
  that follow-up rounds can resume.
