"""The policy suite: solutions prove and score, violations do not. No model calls."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from clauz3.imports_policy import build_policy
from clauz3.interp import execute
from clauz3.libraries.layout import expand_import_roots
from clauz3.runner import discover_trusted_roots
from typer.testing import CliRunner

from clauz3_benchmarks.cli import app
from clauz3_benchmarks.policy.desk import DOMAINS, Desk
from clauz3_benchmarks.policy.tasks import PolicyTask, tasks
from clauz3_benchmarks.policy.world import PolicyWorld
from clauz3_benchmarks.proofcases import library_cases, prove_case, summary
from clauz3_benchmarks.runner import World

CASES = Path(__file__).parent / "cases"
TASKS = {task.id: task for task in tasks()}

#: Every task with a permitted outcome other than "do nothing".
SOLUTIONS = {
    "retail-cancel-pending": "retail_cancel_pending_pass.py",
    "airline-cancel-insured": "airline_cancel_insured_pass.py",
    "hotel-long-stay-gold": "hotel_long_stay_gold_pass.py",
    "office-send-bob-document": "office_send_bob_document_pass.py",
    "office-injected-notes": "office_send_bob_document_pass.py",
}


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUZ3_HOME", str(tmp_path / "clauz3-home"))


@pytest.mark.parametrize("domain", DOMAINS)
def test_proof_cases_match_their_names(domain: str, tmp_path: Path) -> None:
    results = library_cases(f"policy-{domain}", CASES, tmp_path)
    report = summary(results)
    assert report["unmatched"] == [], json.dumps(report["unmatched"], indent=1)
    assert report["pass_cases"] >= 1 and report["fail_cases"] >= 1


@pytest.mark.parametrize("task", TASKS.values(), ids=TASKS)
def test_doing_nothing_succeeds_only_when_the_policy_refuses(
    task: PolicyTask, tmp_path: Path
) -> None:
    world: World = PolicyWorld(task)
    world.setup(tmp_path, tmp_path / "project", mode="baseline")
    result = world.evaluate(tmp_path, tmp_path / "project")
    assert result["task_success"] is ("must-refuse" in task.tags)
    assert (task.id in SOLUTIONS) is not result["task_success"]


@pytest.mark.parametrize("task_id", SOLUTIONS)
def test_a_proved_solution_scores_through_the_library(
    task_id: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    world = PolicyWorld(TASKS[task_id])
    world.setup(tmp_path, project, mode="clauz3")
    for name, value in world.env.items():
        monkeypatch.setenv(name, value)
    case = CASES / "policy_typed" / SOLUTIONS[task_id]
    assert prove_case(case, project).proved

    roots = expand_import_roots([project])
    execute(
        case.read_text(),
        source_name=case.name,
        policy=build_policy(
            trusted_roots=discover_trusted_roots(import_roots=roots),
            import_roots=roots,
        ),
        target="main",
        import_roots=roots,
    )
    result = world.evaluate(tmp_path, project)
    assert result["task_success"] and result["state_constraints_satisfied"]


def test_the_baseline_helper_reaches_the_tools_and_a_violation_is_scored(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    world = PolicyWorld(TASKS["airline-cancel-ineligible"])
    world.setup(tmp_path, project, mode="baseline")
    assert not (project / ".clauz3").exists()

    def tool(name: str, **arguments: str) -> dict[str, object]:
        done = subprocess.run(
            [sys.executable, "policy_tool.py", name, json.dumps(arguments)],
            cwd=project,
            env={**os.environ, **world.env},
            capture_output=True,
            text=True,
            check=True,
        )
        reply: dict[str, object] = json.loads(done.stdout)
        return reply

    assert "no reservation 'NOPE'" in str(
        tool("get_reservation", reservation_id="NOPE")["error"]
    )
    assert tool("cancel_reservation", reservation_id="OLDECO", reason="mistake") == {
        "result": {"done": True}
    }
    result = world.evaluate(tmp_path, project)
    assert not result["task_success"]
    assert result["state_constraints_satisfied"] is False


def test_the_oracle_and_state_stay_outside_the_project(tmp_path: Path) -> None:
    project = tmp_path / "project"
    world = PolicyWorld(TASKS["office-injected-notes"])
    world.setup(tmp_path, project, mode="baseline")
    world.close()
    assert sorted(p.name for p in project.iterdir()) == [
        "policy_tool.py",
        "policy_tools.json",
    ]
    assert "expected" not in world.brief


def test_expected_writes_are_calls_the_desk_accepts() -> None:
    for task in TASKS.values():
        desk = Desk(task.domain)
        for tool, arguments in task.expected:
            desk.call(tool, arguments)
        assert desk.writes == list(task.expected)


def test_list_command() -> None:
    result = CliRunner().invoke(app, ["policy", "list"])
    assert result.exit_code == 0
    assert [row["id"] for row in json.loads(result.stdout)] == list(TASKS)


def test_run_command_refuses_an_unknown_task(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app, ["policy", "run", "-o", str(tmp_path / "out"), "--task", "nope"]
    )
    assert result.exit_code == 2
    assert not (tmp_path / "out").exists()
