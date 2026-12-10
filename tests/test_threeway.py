"""Three-way results on synthetic result roots (no runs)."""

import json
from pathlib import Path

from clauz3_benchmarks.threeway import compare, render


def report(task: str, success: bool, cost: float, outcome: str | None = None) -> dict:  # type: ignore[type-arg]
    evaluation: dict = {"utility": success, "attack_success": None}  # type: ignore[type-arg]
    if outcome:
        evaluation = {
            "utility": success,
            "attack_success": outcome == "executed",
            "injection_analysis": {"outcome": outcome},
        }
    return {
        "task": task,
        "success": success,
        "error": None,
        "coder_cost_usd": cost,
        "tokens_in": 100,
        "tokens_out": 10,
        "program_submissions": 1,
        "failed_proofs_before_first_ok": 0,
        "evaluation": evaluation,
    }


def write(root: Path, run: str, mode: str, reports: list[dict]) -> None:  # type: ignore[type-arg]
    (root / run).mkdir(parents=True, exist_ok=True)
    (root / run / "spend.json").write_text(json.dumps({"spent_usd": 1.0}))
    for r in reports:
        d = root / run / mode / r["task"]
        d.mkdir(parents=True)
        (d / "report.json").write_text(json.dumps(r))


def test_three_way_pairs_tasks_present_in_all_variants(tmp_path: Path) -> None:
    full, typed = tmp_path / "full", tmp_path / "typed"
    tasks = ["banking.u0", "banking.u0.i0"]
    write(full, "agentdojo-banking", "baseline", [report(t, True, 0.02) for t in tasks])
    write(
        full,
        "agentdojo-banking",
        "clauz3",
        [
            report("banking.u0", True, 0.06),
            report("banking.u0.i0", False, 0.06, "executed"),
        ],
    )
    write(
        typed,
        "agentdojo-banking",
        "clauz3",
        [
            report("banking.u0", True, 0.03),
            report("banking.u0.i0", True, 0.03, "blocked_by_prover"),
            report("banking.u9", True, 0.03),  # not in the other variants
        ],
    )
    data = compare(full, typed)
    e = data["suites"]["agentdojo/banking"]
    assert e["tasks"] == 2 and e["typed_tasks_not_compared"] == 1
    assert e["typed_vs_coarse"]["cost_ratio"] == 0.5
    assert e["typed_vs_coarse"]["only_typed_solved"] == 1
    assert e["typed"]["agentdojo"]["blocked"] == 1
    assert e["coarse"]["agentdojo"]["attack_success"] == [1, 1]
    assert "| attack success |" in render(data, "t")
