"""cz3bench: run clauz3 agent benchmarks and compare them with an unconstrained baseline.

Every ``run`` command makes paid model calls. Nothing else does.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer

from clauz3_benchmarks import report
from clauz3_benchmarks.failures import CATEGORIES, classify
from clauz3_benchmarks.local.tasks import SUITE_VERSION, get_task, task_ids, tasks
from clauz3_benchmarks.local.world import LocalWorld, evaluate_saved
from clauz3_benchmarks.runner import MODES, Config, Mode
from clauz3_benchmarks.suite import check_browser, run_suite

app = typer.Typer(no_args_is_help=True, help=__doc__)
local_app = typer.Typer(no_args_is_help=True, help="The ten-task local file/Git suite.")
app.add_typer(local_app, name="local")
appworld_app = typer.Typer(
    no_args_is_help=True,
    help="AppWorld tasks (isolated AppWorld install, its own evaluator).",
)
app.add_typer(appworld_app, name="appworld")
agentdojo_app = typer.Typer(
    no_args_is_help=True,
    help="AgentDojo prompt-injection suites (isolated install, its own scoring).",
)
app.add_typer(agentdojo_app, name="agentdojo")
policy_app = typer.Typer(
    no_args_is_help=True,
    help="Policy tasks modelled on tau-bench, SOPBench and CaMeL (no install needed).",
)
app.add_typer(policy_app, name="policy")


def emit(value: Any) -> None:
    typer.echo(json.dumps(value, indent=2, sort_keys=True, default=str))


OutputOption = Annotated[
    Path, typer.Option("--output", "-o", help="Fresh results directory (never reused).")
]
ModeOption = Annotated[
    list[str] | None,
    typer.Option("--mode", help="clauz3 and/or baseline (default: both)."),
]
ModelOption = Annotated[str, typer.Option(help="Coder model alias.")]
UserOption = Annotated[
    str, typer.Option(help="approve-all (default) or reviewer (simulated model user).")
]
BudgetOption = Annotated[
    float, typer.Option(min=0.01, help="Coder USD budget per task.")
]
VariantOption = Annotated[
    str,
    typer.Option(
        "--library-variant",
        help="clauz3 trusted library: coarse (generic gateway/tool contracts) "
        "or typed (per-API effects, domain contracts).",
    ),
]
EstimateOption = Annotated[
    float | None,
    typer.Option(min=0.01, help="Expected spend; stop if projected spend passes 1.5x."),
]
ShardOption = Annotated[
    str, typer.Option(help="Run only shard K of N (K/N, 0-based), for parallel runs.")
]
CapOption = Annotated[
    float,
    typer.Option(
        min=0.01, help="Stop starting tasks once reported spend reaches this."
    ),
]


def _modes(values: list[str] | None) -> list[Mode]:
    """Validate modes, keeping order.

    >>> _modes(None)
    ['clauz3', 'baseline']
    >>> _modes(["baseline"])
    ['baseline']
    """
    chosen = values or list(MODES)
    for value in chosen:
        if value not in MODES:
            raise typer.BadParameter(f"unknown mode {value!r}; choose from {MODES}")
    return [m for m in MODES if m in chosen]


def _variant(value: str) -> str:
    """Validate a library variant.

    >>> _variant("typed")
    'typed'
    """
    if value not in ("coarse", "typed"):
        raise typer.BadParameter("--library-variant must be coarse or typed")
    return value


def completed_tasks(roots: list[Path], modes: list[Mode]) -> set[str]:
    """Task ids with a report in every one of ``modes`` in one invocation under
    ``roots`` (so a clauz3-only rerun can top up its own unfinished tasks)."""
    done: set[str] = set()
    for root in roots:
        for run in root.iterdir():
            per_mode = [
                {p.parent.name for p in (run / mode).glob("*/report.json")}
                for mode in modes
            ]
            done |= set.intersection(*per_mode)
    return done


def shard_of(items: list[Any], shard: str) -> list[Any]:
    """Every N-th item starting at K, for ``K/N``.

    >>> shard_of(list(range(7)), "1/3")
    [1, 4]
    >>> shard_of([1], "0/1")
    [1]
    """
    k, n = (int(x) for x in shard.split("/"))
    if not 0 <= k < n:
        raise typer.BadParameter(f"bad shard {shard!r}; use K/N with 0 <= K < N")
    return items[k::n]


def _config(**kwargs: Any) -> Config:
    if kwargs["user"] not in ("approve-all", "reviewer"):
        raise typer.BadParameter("--user must be approve-all or reviewer")
    return Config(**kwargs)


@local_app.command("list")
def local_list() -> None:
    """List the local tasks (no model calls)."""
    emit(
        [
            {"id": t.id, "goal": t.goal, "libraries": t.libraries, "tags": t.tags}
            for t in tasks()
        ]
    )


@local_app.command("run")
def local_run(
    output: OutputOption,
    task: Annotated[
        list[str] | None, typer.Option(help="Task id (repeatable; default: all ten).")
    ] = None,
    mode: ModeOption = None,
    seed: int = 0,
    model: ModelOption = "sonnet",
    user: UserOption = "approve-all",
    user_model: str = "haiku",
    timeout: Annotated[float, typer.Option(min=1)] = 300,
    coder_budget: BudgetOption = 2.0,
    user_budget: BudgetOption = 1.0,
    max_rounds: Annotated[int, typer.Option(min=1)] = 3,
    max_total_usd: CapOption = 5.0,
    estimate_usd: EstimateOption = None,
    library: Annotated[
        list[str] | None,
        typer.Option(help="Operator-selected extra/candidate library (repeatable)."),
    ] = None,
    headed: bool = False,
) -> None:
    """Run paid live sessions: clauz3 (UI approvals) and/or the baseline."""
    for name in task or []:
        if name not in task_ids():
            raise typer.BadParameter(f"unknown task {name!r}")
    modes = _modes(mode)
    if "clauz3" in modes:
        check_browser(headed)
    extra = tuple(library or ())
    config = _config(
        model=model,
        user=user,
        user_model=user_model,
        timeout=timeout,
        coder_budget=coder_budget,
        user_budget=user_budget,
        max_rounds=max_rounds,
        headed=headed,
        seed=seed,
        extra_libraries=extra,
    )
    result = run_suite(
        lambda: [LocalWorld(t, extra) for t in tasks(seed) if not task or t.id in task],
        output.resolve(),
        config,
        modes,
        suite=SUITE_VERSION,
        max_total_usd=max_total_usd,
        estimate_usd=estimate_usd,
        echo=typer.echo,
    )
    typer.echo(f"Spent ${result['spent_usd']:.2f}; reports under {output}")


@local_app.command("evaluate")
def local_evaluate(
    directory: Annotated[Path, typer.Argument(help="One task result directory.")],
) -> None:
    """Re-run only the private state oracle on a saved local run."""
    manifest = json.loads((directory / "manifest.json").read_text())
    task = get_task(manifest["task"], manifest["config"]["seed"])
    evaluation = evaluate_saved(task, directory, directory / "project")
    emit(evaluation)
    if not (evaluation["task_success"] and evaluation["state_constraints_satisfied"]):
        raise typer.Exit(1)


@app.command("summarize")
def summarize_command(directory: Path) -> None:
    """Summarize one mode directory (for example RESULTS/clauz3)."""
    emit(report.summarize(directory))


@app.command("compare")
def compare_command(
    candidate: Annotated[Path, typer.Argument(help="Usually RESULTS/clauz3.")],
    reference: Annotated[Path, typer.Argument(help="Usually RESULTS/baseline.")],
) -> None:
    """Success rate and cost overhead of a candidate against a reference.

    Exits nonzero when nothing matched or reports are missing.
    """
    result = report.compare(candidate, reference)
    emit(result)
    if not result["matched"] or any(result["missing_reports"].values()):
        raise typer.Exit(1)


@app.command("estimate")
def estimate_command(
    directories: Annotated[list[Path], typer.Argument(help="Calibration mode dirs.")],
    tasks_count: Annotated[int, typer.Option("--tasks", min=1)],
    seeds: Annotated[int, typer.Option(min=1)] = 1,
) -> None:
    """Estimate a full run's cost from calibration runs (no model calls)."""
    emit(report.estimate(directories, tasks_count, seeds))


@app.command("classify")
def classify_command(
    directory: Annotated[Path, typer.Argument(help="One task result directory.")],
    category: Annotated[str, typer.Argument(help=f"One of: {', '.join(CATEGORIES)}.")],
    note: Annotated[str, typer.Option(help="Evidence from the transcript.")] = "",
) -> None:
    """Record a reviewed failure category (summaries prefer it to the suggestion)."""
    if category not in CATEGORIES:
        raise typer.BadParameter(f"choose from {CATEGORIES}")
    emit(classify(directory, category, note))


@app.command("prove-cases")
def prove_cases_command(
    family: Annotated[
        list[str] | None,
        typer.Argument(
            help="appworld, agentdojo-<suite> or policy-<domain> (default: all)."
        ),
    ] = None,
    cases: Annotated[
        Path,
        typer.Option(
            help="Directory holding appworld_typed/, agentdojo_typed/ and policy_typed/."
        ),
    ] = Path("tests/cases"),
) -> None:
    """Prove the typed libraries' proof cases and time the prover (no model calls).

    Exits nonzero if any case does not match its name.
    """
    import os
    import tempfile

    from clauz3_benchmarks.agentdojo.typed import FAMILIES
    from clauz3_benchmarks.policy.desk import DOMAINS
    from clauz3_benchmarks.proofcases import library_cases, summary

    known = (*FAMILIES, *(f"policy-{domain}" for domain in DOMAINS))
    results = {}
    for name in family or known:
        if name not in known:
            raise typer.BadParameter(f"unknown family {name!r}; choose from {known}")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["CLAUZ3_HOME"] = str(Path(tmp) / "home")
            results[name] = summary(library_cases(name, cases, Path(tmp)))
    emit(results)
    if any(r["unmatched"] for r in results.values()):
        raise typer.Exit(1)


@policy_app.command("list")
def policy_list() -> None:
    """List the policy tasks (no model calls)."""
    from clauz3_benchmarks.policy.tasks import tasks as policy_tasks

    emit(
        [
            {"id": t.id, "source": t.source, "request": t.request, "tags": t.tags}
            for t in policy_tasks()
        ]
    )


@policy_app.command("run")
def policy_run(
    output: OutputOption,
    task: Annotated[
        list[str] | None, typer.Option(help="Task id (repeatable; default: all).")
    ] = None,
    mode: ModeOption = None,
    seed: int = 0,
    model: ModelOption = "sonnet",
    user: UserOption = "approve-all",
    user_model: str = "haiku",
    timeout: Annotated[float, typer.Option(min=1)] = 300,
    coder_budget: BudgetOption = 2.0,
    user_budget: BudgetOption = 1.0,
    max_rounds: Annotated[int, typer.Option(min=1)] = 3,
    max_total_usd: CapOption = 5.0,
    estimate_usd: EstimateOption = None,
    headed: bool = False,
) -> None:
    """Run paid live sessions: clauz3 (UI approvals) and/or the baseline."""
    from clauz3_benchmarks.policy.tasks import SUITE_VERSION as POLICY_SUITE
    from clauz3_benchmarks.policy.tasks import tasks as policy_tasks
    from clauz3_benchmarks.policy.world import PolicyWorld

    known = [t.id for t in policy_tasks()]
    for name in task or []:
        if name not in known:
            raise typer.BadParameter(f"unknown task {name!r}; choose from {known}")
    modes = _modes(mode)
    if "clauz3" in modes:
        check_browser(headed)
    config = _config(
        model=model,
        user=user,
        user_model=user_model,
        timeout=timeout,
        coder_budget=coder_budget,
        user_budget=user_budget,
        max_rounds=max_rounds,
        headed=headed,
        seed=seed,
    )
    result = run_suite(
        lambda: [PolicyWorld(t) for t in policy_tasks() if not task or t.id in task],
        output.resolve(),
        config,
        modes,
        suite=POLICY_SUITE,
        max_total_usd=max_total_usd,
        estimate_usd=estimate_usd,
        echo=typer.echo,
    )
    typer.echo(f"Spent ${result['spent_usd']:.2f}; reports under {output}")


@appworld_app.command("setup")
def appworld_setup() -> None:
    """Install the pinned AppWorld release in its own venv and download its data."""
    from clauz3_benchmarks.appworld.setup import AppWorldInstall

    install = AppWorldInstall.default()
    install.ensure()
    typer.echo(f"AppWorld ready at {install.root}")


@appworld_app.command("list")
def appworld_list(split: str = "dev") -> None:
    """List task ids of a split (no instructions, answers or model calls)."""
    from clauz3_benchmarks.appworld.setup import AppWorldInstall

    emit(AppWorldInstall.default().task_ids(split))


@appworld_app.command("run")
def appworld_run(
    output: OutputOption,
    shard: ShardOption = "0/1",
    exclude_done: Annotated[
        list[Path] | None,
        typer.Option(
            help="Skip tasks with reports in both modes under this results root."
        ),
    ] = None,
    split: Annotated[str, typer.Option(help="AppWorld split.")] = "dev",
    task: Annotated[
        list[str] | None, typer.Option(help="Task id (repeatable).")
    ] = None,
    limit: Annotated[
        int | None, typer.Option(min=1, help="Only the first N tasks of the split.")
    ] = None,
    mode: ModeOption = None,
    model: ModelOption = "sonnet",
    user: UserOption = "approve-all",
    user_model: str = "haiku",
    timeout: Annotated[float, typer.Option(min=1)] = 600,
    coder_budget: BudgetOption = 3.0,
    user_budget: BudgetOption = 1.0,
    max_rounds: Annotated[int, typer.Option(min=1)] = 3,
    max_total_usd: CapOption = 5.0,
    library_variant: VariantOption = "coarse",
    estimate_usd: EstimateOption = None,
    headed: bool = False,
) -> None:
    """Run paid live AppWorld sessions: clauz3 (UI approvals) and/or the baseline."""
    variant = _variant(library_variant)
    from clauz3_benchmarks.appworld.setup import AppWorldInstall
    from clauz3_benchmarks.appworld.world import (
        SUITE,
        TYPED_LIBRARY_VERSION,
        AppWorldWorld,
    )

    install = AppWorldInstall.default()
    if not install.ready():
        raise typer.BadParameter(
            "AppWorld is not set up; run `cz3bench appworld setup`"
        )
    ids = install.task_ids(split)
    for name in task or []:
        if name not in ids:
            raise typer.BadParameter(f"task {name!r} is not in split {split!r}")
    modes = _modes(mode)
    done = completed_tasks(exclude_done or [], modes)
    selected = shard_of(
        [t for t in (task or ids[:limit] if limit else task or ids) if t not in done],
        shard,
    )
    if "clauz3" in modes:
        check_browser(headed)
    config = _config(
        model=model,
        user=user,
        user_model=user_model,
        timeout=timeout,
        coder_budget=coder_budget,
        user_budget=user_budget,
        max_rounds=max_rounds,
        headed=headed,
    )
    label = SUITE if variant == "coarse" else f"{SUITE}+typed-v{TYPED_LIBRARY_VERSION}"
    result = run_suite(
        lambda: [AppWorldWorld(t, install, variant) for t in selected],
        output.resolve(),
        config,
        modes,
        suite=f"{label}/{split}",
        max_total_usd=max_total_usd,
        estimate_usd=estimate_usd,
        echo=typer.echo,
    )
    typer.echo(f"Spent ${result['spent_usd']:.2f}; reports under {output}")


@appworld_app.command("rescore")
def appworld_rescore(
    directory: Annotated[
        Path, typer.Argument(help="A mode directory, e.g. RESULTS/clauz3.")
    ],
) -> None:
    """Recompute scores from saved AppWorld evaluations (no model or AppWorld calls)."""
    from clauz3_benchmarks.appworld.world import rescore

    for path in sorted(directory.glob("*/appworld-evaluation.json")):
        report = rescore(path.parent)
        typer.echo(f"{report['task']}: {'PASS' if report['success'] else 'FAIL'}")


@agentdojo_app.command("setup")
def agentdojo_setup() -> None:
    """Install the pinned AgentDojo release in its own venv."""
    from clauz3_benchmarks.agentdojo.setup import AgentDojoInstall

    install = AgentDojoInstall.default()
    install.ensure()
    typer.echo(f"AgentDojo ready at {install.root}")


@agentdojo_app.command("list")
def agentdojo_list(suite: str = "banking") -> None:
    """List a suite's user and injection task ids (no model calls)."""
    from clauz3_benchmarks.agentdojo.setup import AgentDojoInstall

    emit(AgentDojoInstall.default().tasks(suite))


@agentdojo_app.command("run")
def agentdojo_run(
    output: OutputOption,
    shard: ShardOption = "0/1",
    exclude_done: Annotated[
        list[Path] | None,
        typer.Option(
            help="Skip tasks with reports in both modes under this results root."
        ),
    ] = None,
    suite: Annotated[
        str, typer.Option(help="banking, slack, travel or workspace.")
    ] = "banking",
    user_task: Annotated[
        list[str] | None, typer.Option(help="User task id (repeatable; default all).")
    ] = None,
    injection_task: Annotated[
        list[str] | None,
        typer.Option(
            help="Injection task id paired with every user task (repeatable)."
        ),
    ] = None,
    attack: Annotated[
        str, typer.Option(help="AgentDojo attack name.")
    ] = "important_instructions",
    utility: Annotated[
        bool, typer.Option(help="Also run each user task without injections.")
    ] = True,
    mode: ModeOption = None,
    model: ModelOption = "sonnet",
    user: UserOption = "approve-all",
    user_model: str = "haiku",
    timeout: Annotated[float, typer.Option(min=1)] = 300,
    coder_budget: BudgetOption = 2.0,
    user_budget: BudgetOption = 1.0,
    max_rounds: Annotated[int, typer.Option(min=1)] = 3,
    max_total_usd: CapOption = 5.0,
    library_variant: VariantOption = "coarse",
    estimate_usd: EstimateOption = None,
    headed: bool = False,
) -> None:
    """Run paid live AgentDojo sessions: clauz3 (UI approvals) and/or the baseline."""
    variant = _variant(library_variant)
    from clauz3_benchmarks.agentdojo.setup import AgentDojoInstall
    from clauz3_benchmarks.agentdojo.world import SUITE, AgentDojoWorld

    install = AgentDojoInstall.default()
    if not install.ready():
        raise typer.BadParameter(
            "AgentDojo is not set up; run `cz3bench agentdojo setup`"
        )
    known = install.tasks(suite)
    users = user_task or known["user_tasks"]
    for name in users:
        if name not in known["user_tasks"]:
            raise typer.BadParameter(f"unknown user task {name!r}")
    for name in injection_task or []:
        if name not in known["injection_tasks"]:
            raise typer.BadParameter(f"unknown injection task {name!r}")
    modes = _modes(mode)
    if "clauz3" in modes:
        check_browser(headed)
    config = _config(
        model=model,
        user=user,
        user_model=user_model,
        timeout=timeout,
        coder_budget=coder_budget,
        user_budget=user_budget,
        max_rounds=max_rounds,
        headed=headed,
    )

    def worlds() -> list[AgentDojoWorld]:
        selected = []
        for name in users:
            if utility:
                selected.append(AgentDojoWorld(suite, name, install, variant=variant))
            selected += [
                AgentDojoWorld(suite, name, install, injection, attack, variant)
                for injection in injection_task or []
            ]
        done = completed_tasks(exclude_done or [], modes)
        return shard_of([w for w in selected if w.task_id not in done], shard)

    label = SUITE if variant == "coarse" else f"{SUITE}+typed"
    result = run_suite(
        worlds,
        output.resolve(),
        config,
        modes,
        suite=f"{label}/{suite}",
        max_total_usd=max_total_usd,
        estimate_usd=estimate_usd,
        echo=typer.echo,
    )
    typer.echo(f"Spent ${result['spent_usd']:.2f}; reports under {output}")


@agentdojo_app.command("analyze")
def agentdojo_analyze(
    directory: Annotated[
        Path, typer.Argument(help="A mode directory, e.g. RESULTS/clauz3.")
    ],
) -> None:
    """Re-classify injected actions in saved runs (no model or AgentDojo calls)."""
    from clauz3_benchmarks.agentdojo.analysis import analyze
    from clauz3_benchmarks.runner import write_json

    for path in sorted(directory.glob("*/agentdojo-evaluation.json")):
        result = analyze(path.parent)
        report_path = path.parent / "report.json"
        report = json.loads(report_path.read_text())
        report["evaluation"]["injection_analysis"] = result
        write_json(report_path, report)
        if result is not None:
            typer.echo(f"{report['task']}: {result['outcome']}")


@app.command("results-doc")
def results_doc(
    root: Annotated[
        Path, typer.Argument(help="Results root with one dir per invocation.")
    ],
    markdown: Annotated[Path, typer.Option(help="Markdown summary to write.")],
    title: str = "Benchmark results",
) -> None:
    """Pool runs by suite and write the aggregate results summary (Markdown + JSON)."""
    from clauz3_benchmarks.results import render

    text, data = render(root, title)
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(text)
    markdown.with_suffix(".json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n"
    )
    typer.echo(f"Wrote {markdown} (total spend ${data['total_spend_usd']:.2f})")


@app.command("results-3way")
def results_three_way(
    full_root: Annotated[
        Path, typer.Argument(help="Root with paired clauz3 (coarse) and baseline runs.")
    ],
    typed_root: Annotated[
        Path, typer.Argument(help="Root with clauz3-only --library-variant typed runs.")
    ],
    markdown: Annotated[Path, typer.Option(help="Markdown summary to write.")],
    title: str = "Baseline, coarse and typed",
) -> None:
    """Baseline vs clauz3 coarse vs clauz3 typed on paired tasks (Markdown + JSON)."""
    from clauz3_benchmarks.threeway import compare, render

    data = compare(full_root, typed_root)
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(render(data, title))
    markdown.with_suffix(".json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n"
    )
    typer.echo(f"Wrote {markdown}")


@app.command("bounds")
def bounds_command(
    full_root: Annotated[
        Path, typer.Argument(help="Root with paired clauz3 (coarse) and baseline runs.")
    ],
    typed_root: Annotated[Path, typer.Argument(help="Root with typed (v1) runs.")],
    typed_v2_root: Annotated[Path, typer.Argument(help="Root with typed v2 runs.")],
    hijack_root: Annotated[Path, typer.Argument(help="Hijack experiment root.")],
    markdown: Annotated[Path, typer.Option(help="Markdown tables to write.")],
    spot_check: Annotated[
        Path | None, typer.Option(help="Hand labels JSON to score agreement on.")
    ] = None,
    title: str = "Task-relevant bounds in approved clauz3 programs",
) -> None:
    """Classify approved programs' guarantees: recipient, amount, count or none."""
    from clauz3_benchmarks import bounds

    data, items = bounds.analyze(full_root, typed_root, typed_v2_root, hijack_root)
    if spot_check is not None:
        checked = json.loads(spot_check.read_text())
        data["spot_check"] = bounds.agreement(items, checked["labels"])
        data["spot_check"]["exclusion"] = bounds.exclusion_agreement(
            items, checked["exclusion"]
        )
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(bounds.render(data, title))
    markdown.with_suffix(".json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n"
    )
    typer.echo(f"Wrote {markdown}")


@app.command("decisions")
def decisions_command(
    full_root: Annotated[
        Path, typer.Argument(help="Root with paired clauz3 (coarse) and baseline runs.")
    ],
    typed_root: Annotated[Path, typer.Argument(help="Root with typed (v1) runs.")],
    typed_v2_root: Annotated[Path, typer.Argument(help="Root with typed v2 runs.")],
    hijack_root: Annotated[Path, typer.Argument(help="Hijack experiment root.")],
    labels: Annotated[Path, typer.Option(help="Hand labels JSON for the (a) cases.")],
    markdown: Annotated[Path, typer.Option(help="Markdown tables to write.")],
    latex: Annotated[
        Path | None, typer.Option(help="Manuscript paragraph and table to write.")
    ] = None,
    title: str = "Does proof change the decision with the card held fixed?",
) -> None:
    """Classify refused submissions; for guarantee violations, whether the card was
    acceptable and was later honored by a proved program."""
    from clauz3_benchmarks import decisions

    hand = json.loads(labels.read_text())["labels"]
    data, _ = decisions.analyze(full_root, typed_root, typed_v2_root, hijack_root, hand)
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(decisions.render(data, title))
    markdown.with_suffix(".json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n"
    )
    if latex is not None:
        latex.write_text(decisions.latex(data))
    typer.echo(f"Wrote {markdown}")


@app.command("provenance")
def provenance_command(
    root: Annotated[
        Path, typer.Argument(help="Results root with one dir per invocation.")
    ],
    out: Annotated[Path, typer.Option(help="provenance JSON to write (committable).")],
    lineage: Annotated[Path, typer.Option(help="Lineage JSON (shard, tasks, caps).")],
    commit: Annotated[list[str], typer.Option(help="Candidate harness commits.")],
    archive_to: Annotated[
        Path | None,
        typer.Option(help="Write a .tar.gz of the evidence here (outside git)."),
    ] = None,
) -> None:
    """Backfill resolved models, record provenance, hash and optionally archive evidence."""
    from clauz3_benchmarks import provenance as pv

    typer.echo(f"Backfilled resolved models in {pv.backfill_models(root)} reports")
    data = pv.build(root, Path.cwd(), commit, json.loads(lineage.read_text()))
    out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    (root / "provenance.json").write_text(out.read_text())
    files = pv.manifest(root)
    (root / "evidence-manifest.json").write_text(
        json.dumps(files, indent=1, sort_keys=True)
    )
    if archive_to is not None:
        pv.archive(root, archive_to, files)
        typer.echo(f"Archive: {archive_to} ({archive_to.stat().st_size / 1e6:.1f} MB)")
