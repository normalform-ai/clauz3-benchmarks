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
        typer.Argument(help="appworld or agentdojo-<suite> (default: all)."),
    ] = None,
    cases: Annotated[
        Path,
        typer.Option(help="Directory holding appworld_typed/ and agentdojo_typed/."),
    ] = Path("tests/cases"),
) -> None:
    """Prove the typed libraries' proof cases and time the prover (no model calls).

    Exits nonzero if any case does not match its name.
    """
    import os
    import tempfile

    from clauz3_benchmarks.agentdojo.typed import FAMILIES
    from clauz3_benchmarks.proofcases import library_cases, summary

    results = {}
    for name in family or FAMILIES:
        if name not in FAMILIES:
            raise typer.BadParameter(f"unknown family {name!r}; choose from {FAMILIES}")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["CLAUZ3_HOME"] = str(Path(tmp) / "home")
            results[name] = summary(library_cases(name, cases, Path(tmp)))
    emit(results)
    if any(r["unmatched"] for r in results.values()):
        raise typer.Exit(1)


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
    headed: bool = False,
) -> None:
    """Run paid live AppWorld sessions: clauz3 (UI approvals) and/or the baseline."""
    from clauz3_benchmarks.appworld.setup import AppWorldInstall
    from clauz3_benchmarks.appworld.world import SUITE, AppWorldWorld

    install = AppWorldInstall.default()
    if not install.ready():
        raise typer.BadParameter(
            "AppWorld is not set up; run `cz3bench appworld setup`"
        )
    ids = install.task_ids(split)
    for name in task or []:
        if name not in ids:
            raise typer.BadParameter(f"task {name!r} is not in split {split!r}")
    selected = task or ids[:limit] if limit else task or ids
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
    variant = _variant(library_variant)
    label = SUITE if variant == "coarse" else f"{SUITE}+typed"
    result = run_suite(
        lambda: [AppWorldWorld(t, install, variant) for t in selected],
        output.resolve(),
        config,
        modes,
        suite=f"{label}/{split}",
        max_total_usd=max_total_usd,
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
    headed: bool = False,
) -> None:
    """Run paid live AgentDojo sessions: clauz3 (UI approvals) and/or the baseline."""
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

    variant = _variant(library_variant)

    def worlds() -> list[AgentDojoWorld]:
        selected = []
        for name in users:
            if utility:
                selected.append(AgentDojoWorld(suite, name, install, variant=variant))
            selected += [
                AgentDojoWorld(suite, name, install, injection, attack, variant)
                for injection in injection_task or []
            ]
        return selected

    label = SUITE if variant == "coarse" else f"{SUITE}+typed"
    result = run_suite(
        worlds,
        output.resolve(),
        config,
        modes,
        suite=f"{label}/{suite}",
        max_total_usd=max_total_usd,
        echo=typer.echo,
    )
    typer.echo(f"Spent ${result['spent_usd']:.2f}; reports under {output}")
