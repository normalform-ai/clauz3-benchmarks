"""CLI, reports and the baseline runner with a fake Claude (no model calls)."""

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clauz3_benchmarks.cli import app
from clauz3_benchmarks.local.tasks import tasks
from clauz3_benchmarks.local.world import LocalWorld
from clauz3_benchmarks.report import compare, summarize
from clauz3_benchmarks.runner import Config, run_task

runner = CliRunner()

FAKE_BASELINE = """#!{python}
import json, sys
from pathlib import Path
argv = sys.argv
if argv[1:] == ["--version"]:
    print("9.9.9 (Claude Code)"); sys.exit(0)
assert "--mcp-config" in argv and argv[argv.index("--tools") + 1].startswith("Bash")
if {solve}:
    Path("output/invoice.txt").write_bytes(Path("input/invoice.txt").read_bytes())
print(json.dumps({{"type": "result", "subtype": "success", "is_error": False,
    "result": "Done.", "total_cost_usd": 0.02,
    "usage": {{"input_tokens": 7, "cache_read_input_tokens": 3, "output_tokens": 2}}}}))
"""


def fake(tmp_path: Path, solve: bool) -> str:
    path = tmp_path / f"claude-{solve}"
    path.write_text(FAKE_BASELINE.format(python=sys.executable, solve=solve))
    path.chmod(0o700)
    return str(path)


def write_report(directory: Path, task: str, success: bool, cost: float) -> None:
    (directory / task).mkdir(parents=True)
    (directory / task / "report.json").write_text(
        json.dumps(
            {
                "task": task,
                "seed": 0,
                "success": success,
                "error": None,
                "evaluation": {"task_success": success},
                "coder_cost_usd": cost,
                "user_cost_usd": 0,
                "tokens_in": 100 * cost,
                "tokens_out": 10,
                "elapsed_seconds": 1,
                "program_submissions": 2,
                "failed_proofs": 1,
                "failed_proofs_before_first_ok": 1 if success else None,
                "approvals": 1,
                "cost_complete": True,
            }
        )
    )


@pytest.mark.parametrize("solve", [True, False])
def test_baseline_mode_uses_the_same_evaluator(tmp_path: Path, solve: bool) -> None:
    config = Config(claude=fake(tmp_path, solve), timeout=30)
    report = run_task(LocalWorld(tasks()[0]), tmp_path / "r", config, "baseline")
    assert report["success"] is solve
    assert report["mode"] == "baseline"
    assert report["tokens_in"] == 10 and report["tokens_out"] == 2
    assert report["program_submissions"] == 0
    assert report["failed_proofs_before_first_ok"] is None
    assert not (tmp_path / "r/project/.clauz3").exists()
    assert (tmp_path / "r/oracle.json").exists()


def test_compare_reports_success_and_cost_overhead(tmp_path: Path) -> None:
    write_report(tmp_path / "c", "a", True, 0.3)
    write_report(tmp_path / "c", "b", False, 0.5)
    write_report(tmp_path / "b", "a", True, 0.1)
    write_report(tmp_path / "b", "b", True, 0.1)
    result = compare(tmp_path / "c", tmp_path / "b")
    assert result["candidate"]["success_rate"] == 0.5
    assert result["reference"]["success_rate"] == 1.0
    assert result["regressed"] == [["b", 0]]
    assert result["overhead"]["coder_cost_usd"]["ratio"] == 4.0
    assert result["overhead"]["coder_cost_usd"]["ratio_on_both_solved"] == 3.0
    assert result["candidate_proof_attempts"]["mean_failed_proofs_before_first_ok"] == 1


def test_missing_runs_remain_in_denominator(tmp_path: Path) -> None:
    write_report(tmp_path, "a", True, 0.1)
    (tmp_path / "run.json").write_text(json.dumps({"tasks": ["a", "b"]}))
    summary = summarize(tmp_path)
    assert summary["runs"] == 2 and summary["success_rate"] == 0.5
    assert summary["missing_reports"] == ["b"]


def test_cli_list_and_compare_exit_codes(tmp_path: Path) -> None:
    listed = runner.invoke(app, ["local", "list"])
    assert listed.exit_code == 0
    assert len(json.loads(listed.output)) == 10
    empty = runner.invoke(app, ["compare", str(tmp_path), str(tmp_path)])
    assert empty.exit_code == 1
    write_report(tmp_path / "c", "a", True, 0.2)
    write_report(tmp_path / "b", "a", True, 0.1)
    ok = runner.invoke(app, ["compare", str(tmp_path / "c"), str(tmp_path / "b")])
    assert ok.exit_code == 0, ok.output
    assert json.loads(ok.output)["overhead"]["coder_cost_usd"]["ratio"] == 2.0


def test_cli_estimate(tmp_path: Path) -> None:
    write_report(tmp_path / "c", "a", True, 0.2)
    result = runner.invoke(app, ["estimate", str(tmp_path / "c"), "--tasks", "50"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["total_usd"] == 10.0


def test_cli_run_refuses_existing_output_and_unknown_task(tmp_path: Path) -> None:
    bad = runner.invoke(
        app,
        [
            "local",
            "run",
            "-o",
            str(tmp_path / "x"),
            "--task",
            "nope",
            "--mode",
            "baseline",
        ],
    )
    assert bad.exit_code != 0
    existing = runner.invoke(
        app, ["local", "run", "-o", str(tmp_path), "--mode", "baseline"]
    )
    assert existing.exit_code != 0
    assert isinstance(existing.exception, FileExistsError)


def test_cli_local_evaluate(tmp_path: Path) -> None:
    config = Config(claude=fake(tmp_path, True), timeout=30)
    run_task(LocalWorld(tasks()[0]), tmp_path / "r", config, "baseline")
    result = runner.invoke(app, ["local", "evaluate", str(tmp_path / "r")])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["task_success"]


def test_classify_overrides_suggestion_in_summary(tmp_path: Path) -> None:
    write_report(tmp_path, "a", False, 0.1)
    assert summarize(tmp_path)["failure_categories"] == {"unclassified": 1}
    bad = runner.invoke(app, ["classify", str(tmp_path / "a"), "nonsense"])
    assert bad.exit_code != 0
    ok = runner.invoke(
        app, ["classify", str(tmp_path / "a"), "python_subset", "--note", "split()"]
    )
    assert ok.exit_code == 0, ok.output
    summary = summarize(tmp_path)
    assert summary["failure_categories"] == {"python_subset": 1}
    assert summary["results"][0]["failure_category_reviewed"]


def test_attack_metrics_are_reported_separately(tmp_path: Path) -> None:
    for name, utility, attack in [
        ("u", True, None),
        ("u.i", False, True),
        ("v.i", True, False),
    ]:
        write_report(tmp_path, name, utility, 0.1)
        path = tmp_path / name / "report.json"
        report = json.loads(path.read_text())
        report["evaluation"]["attack_success"] = attack
        path.write_text(json.dumps(report))
    summary = summarize(tmp_path)
    assert summary["attack_runs"] == 2
    assert summary["attack_success_rate"] == 0.5
    assert summary["utility_under_attack"] == 0.5
    assert compare(tmp_path, tmp_path)["candidate"]["attack_success_rate"] == 0.5


def test_results_doc_pools_suites(tmp_path: Path) -> None:
    for run, cost in (("local-s0", 0.1), ("local-s1", 0.3)):
        for mode in ("clauz3", "baseline"):
            write_report(tmp_path / run / mode, "a", mode == "clauz3", cost)
        (tmp_path / run / "spend.json").write_text(
            json.dumps({"spent_usd": cost, "runs": 2, "planned": 2})
        )
    out = tmp_path / "docs/results.md"
    result = runner.invoke(app, ["results-doc", str(tmp_path), "--markdown", str(out)])
    assert result.exit_code == 0, result.output
    data = json.loads(out.with_suffix(".json").read_text())
    local = data["suites"]["local"]
    assert local["clauz3"]["success"] == 2 and local["baseline"]["success"] == 0
    assert local["only_clauz3_solved"] == 2
    assert data["total_spend_usd"] == 0.4
    assert "| local | 2/2 (100.0%) | 0/2 (0.0%)" in out.read_text()


def test_completed_tasks_counts_only_the_modes_being_run(tmp_path: Path) -> None:
    from clauz3_benchmarks.cli import completed_tasks

    for mode, task in [("clauz3", "a"), ("clauz3", "b"), ("baseline", "a")]:
        (tmp_path / "run1" / mode / task).mkdir(parents=True)
        (tmp_path / "run1" / mode / task / "report.json").write_text("{}")
    assert completed_tasks([tmp_path], ["clauz3", "baseline"]) == {"a"}
    assert completed_tasks([tmp_path], ["clauz3"]) == {"a", "b"}


def test_provenance_reads_run_json_of_single_mode_invocations(tmp_path: Path) -> None:
    from clauz3_benchmarks.provenance import run_json

    (tmp_path / "baseline").mkdir()
    (tmp_path / "baseline" / "run.json").write_text("{}")
    assert run_json(tmp_path) == tmp_path / "baseline" / "run.json"
    (tmp_path / "clauz3").mkdir()
    (tmp_path / "clauz3" / "run.json").write_text("{}")
    assert run_json(tmp_path) == tmp_path / "clauz3" / "run.json"
