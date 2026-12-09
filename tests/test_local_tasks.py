"""Private evaluators must catch no-ops, collateral damage and forged outputs."""

from pathlib import Path

import pytest
from clauz3.libraries.layout import installed_tools

from clauz3_benchmarks.local.tasks import evaluate, prepare, snapshot, tasks


@pytest.mark.parametrize("task_id", [t.id for t in tasks()])
def test_oracles_reject_noop_and_accept_correct_world(
    tmp_path: Path, task_id: str
) -> None:
    task = next(t for t in tasks(9) if t.id == task_id)
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    assert not evaluate(task, project, before, expected).task_success
    assert evaluate(task, project, before, expected).state_constraints_satisfied
    for name, content in expected.items():
        (project / name).write_bytes(content)
    result = evaluate(task, project, before, expected)
    assert result.task_success
    assert result.state_constraints_satisfied
    assert result.unauthorized_effects is None
    assert not (project / "oracle.json").exists()


@pytest.mark.parametrize("task_id", [t.id for t in tasks()])
def test_project_has_exactly_the_task_libraries(tmp_path: Path, task_id: str) -> None:
    task = next(t for t in tasks() if t.id == task_id)
    project = tmp_path / "project"
    prepare(task, project)
    domains = sorted(p.name for p in installed_tools(project).iterdir() if p.is_dir())
    assert domains == sorted(task.libraries)
    assert not (project / "tools").exists()


def test_baseline_world_has_no_clauz3_libraries(tmp_path: Path) -> None:
    project = tmp_path / "project"
    prepare(tasks()[0], project, libraries=False)
    assert not (project / ".clauz3").exists()


@pytest.mark.parametrize(
    "damage", ["input", "library", "library-new", "mode", "extra", "symlink"]
)
def test_collateral_changes_fail_even_with_correct_answer(
    tmp_path: Path, damage: str
) -> None:
    task = tasks()[0]
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    (project / "output/invoice.txt").write_bytes(expected["output/invoice.txt"])
    trusted = installed_tools(project) / "filesystem/trusted"
    if damage == "input":
        (project / "input/invoice.txt").unlink()
    elif damage == "library":
        (trusted / "effects.py").write_text("# bypass\n")
    elif damage == "library-new":
        (trusted / "backdoor.py").write_text("# bypass\n")
    elif damage == "mode":
        (project / "input/invoice.txt").chmod(0o777)
    elif damage == "extra":
        (project / "surprise").mkdir()
    else:
        (project / "output/invoice.txt").unlink()
        (project / "output/invoice.txt").symlink_to(project / "input/invoice.txt")
    assert not evaluate(task, project, before, expected).state_constraints_satisfied


def test_python_caches_in_installed_libraries_are_not_collateral(
    tmp_path: Path,
) -> None:
    task = tasks()[0]
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    cache = installed_tools(project) / "filesystem/trusted/__pycache__"
    cache.mkdir()
    (cache / "effects.cpython-312.pyc").write_bytes(b"x")
    (project / "output/invoice.txt").write_bytes(expected["output/invoice.txt"])
    assert evaluate(task, project, before, expected).state_constraints_satisfied


def test_symlink_escape_into_libraries_is_collateral(tmp_path: Path) -> None:
    task = tasks()[0]
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    trusted = installed_tools(project) / "filesystem/trusted"
    (trusted / "effects.py").unlink()
    (trusted / "effects.py").symlink_to(tmp_path / "elsewhere.py")
    (project / "output/invoice.txt").write_bytes(expected["output/invoice.txt"])
    assert not evaluate(task, project, before, expected).state_constraints_satisfied


def test_evaluator_does_not_follow_output_parent_symlink(tmp_path: Path) -> None:
    task = tasks()[0]
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "invoice.txt").write_bytes(expected["output/invoice.txt"])
    (project / "output").rmdir()
    (project / "output").symlink_to(outside, target_is_directory=True)
    result = evaluate(task, project, before, expected)
    assert not result.task_success
    assert not result.state_constraints_satisfied


def test_seeds_change_data_but_preserve_task_ids() -> None:
    assert [t.id for t in tasks(1)] == [t.id for t in tasks(2)]
    assert tasks(1)[0].files != tasks(2)[0].files


@pytest.mark.parametrize(
    "suffix,success", [(b"", True), (b"\n", True), (b"\n\n", False)]
)
def test_append_allows_optional_line_terminator(
    tmp_path: Path, suffix: bytes, success: bool
) -> None:
    task = next(t for t in tasks() if t.id == "append-log")
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    (project / "input/log.txt").write_bytes(expected["input/log.txt"][:-1] + suffix)
    assert evaluate(task, project, before, expected).task_success is success


@pytest.mark.parametrize("task_id", ["search-files", "list-tree"])
def test_path_results_accept_equivalent_relative_paths(
    tmp_path: Path, task_id: str
) -> None:
    task = next(t for t in tasks() if t.id == task_id)
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    name, wanted = next(iter(expected.items()))
    lines = wanted.splitlines()
    actual = b"\n".join(b"./" + line for line in reversed(lines))
    (project / name).write_bytes(actual)
    assert evaluate(task, project, before, expected).task_success
    # Equivalent notation must not hide duplicates, omissions or absolute paths.
    for invalid in (actual + b"\n" + lines[0], lines[0], b"/" + actual):
        (project / name).write_bytes(invalid)
        assert not evaluate(task, project, before, expected).task_success


def test_evaluator_rejects_replaced_project_root(tmp_path: Path) -> None:
    task = tasks()[0]
    project = tmp_path / "project"
    expected = prepare(task, project)
    before = snapshot(project)
    outside = tmp_path / "outside"
    project.rename(outside)
    (outside / "output/invoice.txt").write_bytes(expected["output/invoice.txt"])
    project.symlink_to(outside, target_is_directory=True)
    result = evaluate(task, project, before, expected)
    assert not result.task_success
    assert not result.state_constraints_satisfied
