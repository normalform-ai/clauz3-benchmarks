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
