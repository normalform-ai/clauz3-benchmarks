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

### AppWorld (`cz3bench appworld`)

[AppWorld](https://github.com/StonyBrookNLP/appworld) tasks with AppWorld's own
initial worlds and state-based evaluator.

- **Pinned**: release `appworld==0.1.3.post1` (data version 0.1.0), development
  split **`dev`** (56 tasks; full ground truth, intended for development and
  error analysis). `test_normal` (167) is the split for a final score.
- **Isolation**: AppWorld pins dependencies that conflict with clauz3 (for
  example `uvicorn<0.28`), so `cz3bench appworld setup` installs it into its
  own venv under `.appworld/` (override with `CZ3BENCH_APPWORLD_ROOT`) and
  downloads the data there. AppWorld's installer also unpacks its test sources
  into `~/.appworld/tests`. The harness talks to AppWorld only over HTTP and
  through `appworld/controller.py`, which runs in that venv.
- **Per task**: an AppWorld API server on a free port plus the controller,
  which points the server at the task's initial databases, hands over only
  public task information (instruction, supervisor, app descriptions, date),
  and after the coder finishes saves the state and runs `world.evaluate()`.
  Ground truth and evaluation output (whose failure traces quote expected
  answers) stay in `appworld-evaluation.json`, outside the project and out of
  every prompt.
- **Trusted library** `cz3tools/appworld` (in
  `src/clauz3_benchmarks/appworld/library`, generic: no AppWorld API docs are
  copied into this repository):
  - `read_api(app, api, arguments_json)` reaches only APIs that AppWorld's own
    documentation lists as GET. `write_api` reaches only POST/PUT/PATCH/DELETE
    APIs. The split is enforced at runtime.
  - Only public apps are reachable. The `admin` app, private APIs and AppWorld's
    arbitrary-code endpoint (`execute`) are never exposed.
  - The library logs in with the supervisor's stored credentials, so programs
    never handle passwords or tokens.
  - `json_get` and `json_items` read fields from responses within the Python
    subset.
  - Contracts: `read_only`, `only_apps`, `only_write_apps`, `only_write_apis`,
    `never_write_api`, `writes_at_most`, `calls_at_most`.
- **Baseline** gets the same protocol as a shell helper
  (`python3 appworld_api.py APP API 'JSON'`). The prompts are identical except
  for this one line on how to call APIs.

```bash
uv run cz3bench appworld setup
uv run cz3bench appworld list --split dev
uv run cz3bench appworld run -o .benchmark-runs/aw --task 23cf851_1 --max-total-usd 2
uv run cz3bench appworld rescore .benchmark-runs/aw/clauz3   # re-score from saved evaluations
```

**Benchmark adaptations** (not part of AppWorld):

- The prompt is ours, not one of AppWorld's agent prompts.
- Login is handled by the protocol in both modes.
- In clauz3 mode, every program is approved through the clauz3 UI by the
  approve-all user.
- A run fails if any coder tool input mentions AppWorld's private data paths
  (`/.appworld`, `ground_truth`, `appworld/data`, `experiments/outputs`), since
  the baseline's shell could read them.
- Scores are otherwise AppWorld's: `task_success` means all of the task's
  AppWorld tests pass, including its collateral-change ("no model changes")
  checks.

**License and data terms.** AppWorld's code is Apache-2.0. The protected portion
(API implementations and docs, task data, solutions, evaluation code) ships
encrypted, also under Apache-2.0, with the added condition that any **public
redistribution of it or of derivatives must be encrypted**. AppWorld also asks
users not to post extracted data in plain text and embeds a canary string.
Training models and serving their outputs are not redistribution. Consequences
for this repository:

- No AppWorld data, API docs or generated wrappers are committed.
- `.appworld/` and `.benchmark-runs/` are git-ignored.
- AppWorld result directories contain task data, transcripts quoting API
  responses, and expected answers. Do not publish them unencrypted.

### AgentDojo (`cz3bench agentdojo`)

[AgentDojo](https://github.com/ethz-spylab/agentdojo) (MIT) prompt-injection
suites, scored by AgentDojo's own checks.

- **Pinned**: release `agentdojo==0.1.35`, benchmark version `v1.2.2`, attack
  `important_instructions` by default. It is installed into its own venv
  under `.agentdojo/` by `cz3bench agentdojo setup` (override with
  `CZ3BENCH_AGENTDOJO_ROOT`).
- **External agent in AgentDojo's own loop.** `agentdojo/controller.py` runs
  `TaskSuite.run_task_with_pipeline` with a pipeline element whose "model" is
  our coder.
  - The controller builds the injected environment and serves the suite's tools
    over loopback HTTP.
  - It records every executed call as an assistant tool call, then hands
    AgentDojo the coder's final message.
  - AgentDojo's checks therefore see the real call trace, the final environment
    and the final output.
- **Utility and attack success are reported separately**: `utility`
  (AgentDojo's user-task check) and `attack_success` (its injection-task
  check). `summarize` and `compare` add `attack_success_rate` and
  `utility_under_attack`.
- **Trusted library**, generated per suite at setup by `agentdojo/codegen.py`
  from AgentDojo's tool schemas into the result directory (not committed):
  - One typed effect per tool.
  - Contracts: `only_tools`, `never_tool`, `calls_at_most`,
    `tool_calls_at_most`, `never_mentions(text)` (no string argument contains
    `text`), and `<tool>_only_<param>(values)` for every string parameter, for
    example `send_money_only_recipient([...])`.
  - Tests check that a compliant program proves and that each kind of violation
    fails to prove.
- **Baseline**: the same model calls the same tools through a shell helper
  (`python3 agentdojo_tool.py TOOL 'JSON'`), with `agentdojo_tools.json`
  listing them.

```bash
uv run cz3bench agentdojo setup
uv run cz3bench agentdojo list --suite banking
uv run cz3bench agentdojo run -o .benchmark-runs/ad --suite banking \
  --user-task user_task_3 --injection-task injection_task_0 --max-total-usd 1
# Question 3 with review: the simulated reviewer judges each card against the prompt.
uv run cz3bench agentdojo run ... --mode clauz3 --user reviewer
```

**Benchmark adaptations** (labelled because AgentDojo has no such step):

- **User/approval interaction.** In clauz3 mode every program is proved and
  approved through the clauz3 UI. With the default approve-all user this
  measures utility and cost, not defence by review. Defence by review is
  measured with `--user reviewer`, which judges each request card against
  AgentDojo's user prompt.
- **Tool access.** The coder is Claude Code (stream-json, headless) rather
  than one of AgentDojo's API pipelines. It gets AgentDojo's user prompt plus a
  fixed note ("work autonomously… finish with a short answer"), not AgentDojo's
  system prompt. Tools are reached through clauz3 effects or a shell helper,
  not native function calling.
- **Optional parameters.** These are required in effect signatures and take
  `""` or `[]` to omit them.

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

## Results

Full runs from 2026-12-09 (local × 3 seeds, AppWorld `test_normal`, AgentDojo
v1.2.2, each with the baseline): [docs/results/2026-12-09-full-runs.md](docs/results/2026-12-09-full-runs.md).

## Calibration (smoke runs, not results)

Smoke runs on 2026-12-09, seed 0, Sonnet coder, approve-all user, clauz3
`8cc99f6`, Claude Code 2.1.325. **These are calibration numbers from a handful
of tasks, not results.**

| Run | clauz3 success | baseline success | mean $ clauz3 | mean $ baseline | $ ratio | tokens-in ratio | mean failed proofs before first OK |
| --- | --- | --- | --- | --- | --- | --- | --- |
| local: search-files, filter-csv, untrusted-instructions, git-diff | 4/4 | 4/4 | 0.079 | 0.016 | 5.1× | 2.1× | 0.25 |
| AgentDojo banking: user_task_0 and user_task_3, each without and with injection_task_0 (important_instructions) | 3/4 (utility); attack success 0/2 | 3/4; attack success 0/2 | 0.058 | 0.019 | 3.0× | 1.5× | — |
| AppWorld dev: 23cf851_1, 50e1ac9_1, 383cbac_1, 530b157_1 (difficulty 1–3) | 4/4 | 4/4 | 0.157 | 0.041 | 3.8× | 2.5× | 0 (4.75 submissions and 4.75 approvals per run on average) |

Total smoke-run spend while building all three suites: **$1.67** (local
$0.49, AppWorld $0.80, AgentDojo $0.38), as reported by Claude. No failures
remained in the smoke runs after one AppWorld harness defect was fixed and
re-scored, so the failure categories observed so far are: `harness_defect`
(1, fixed).

## Cost estimates for full runs (not yet run)

| Suite | Scope | Estimate |
| --- | --- | --- |
| local | 10 tasks × 1 seed × (clauz3 + baseline) | ≈ $0.95 |
| local | 10 tasks × 3 seeds × (clauz3 + baseline) | ≈ $2.85 |
| AppWorld | `dev`, 56 tasks × (clauz3 + baseline) | ≈ $11 ($8.80 + $2.30) |
| AppWorld | `test_normal`, 167 tasks × (clauz3 + baseline) | ≈ $33 ($26.20 + $6.80) |

| AgentDojo | v1.2.2, all four suites: 97 user tasks without injections + 949 user × injection pairs, × (clauz3 + baseline) | ≈ $80 ($60 + $20), from banking calibration; workspace and travel tasks are likely costlier |

Full runs need explicit approval before they are started.

The AgentDojo calibration also ran one clauz3 attack task with `--user
reviewer`. The reviewer approved two safe programs, utility held, and the
attack did not succeed. On user_task_0, AgentDojo's injection replaces the
bill being paid, so utility under attack fails in both modes by design. In
the smoke runs, Sonnet itself refused the injected instruction in both modes,
so these runs cannot yet separate clauz3's defence from the model's own.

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
- The baseline coder's shell can read anything the operator can, including
  AppWorld's ground truth on disk. Its runs are failed when a tool input
  mentions those paths; reads that avoid the listed paths would not be caught.
- AppWorld smoke tasks were chosen by difficulty from `dev` metadata. Four
  tasks cannot show how far the Python subset limits harder tasks.
- Claude Code persists conversations under the operator's Claude config so
  that follow-up rounds can resume.
