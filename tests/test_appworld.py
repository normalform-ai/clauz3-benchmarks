"""AppWorld adapter: library, protocol and prompts (deterministic).

The end-to-end tests need a local AppWorld install (`cz3bench appworld setup`)
and are opt-in with CZ3BENCH_APPWORLD_TESTS=1. They use a fake coder; no model
is called.
"""

import json
import os
import sys
from pathlib import Path

import pytest
from clauz3.libraries.install import install_library
from clauz3.libraries.layout import installed_tools

from clauz3_benchmarks.appworld.world import LIBRARY, AppWorldWorld, brief, contaminated
from clauz3_benchmarks.runner import Config, run_task

PUBLIC = {
    "instruction": "How many songs are in my library?",
    "supervisor": {
        "first_name": "A",
        "last_name": "B",
        "email": "a@b.c",
        "phone_number": "1",
    },
    "datetime": "2023-05-18 12:00:00",
    "app_descriptions": {"spotify": "Music."},
}


def test_briefs_differ_only_in_api_access() -> None:
    clauz3, baseline = brief(PUBLIC, "clauz3"), brief(PUBLIC, "baseline")
    assert clauz3.splitlines()[:-1] == baseline.splitlines()[:-1]
    assert "read_api" in clauz3 and "appworld_api.py" in baseline


def test_library_installs_with_its_contracts(tmp_path: Path) -> None:
    install_library(str(LIBRARY), into=tmp_path)
    trusted = installed_tools(tmp_path) / "appworld/trusted"
    assert sorted(p.name for p in trusted.glob("*.py")) == [
        "contracts.py",
        "effects.py",
        "protocol.py",
    ]


def test_contamination_flags_private_data_access(tmp_path: Path) -> None:
    def event(block: dict) -> str:  # type: ignore[type-arg]
        return json.dumps({"message": {"content": [block]}}) + "\n"

    path = tmp_path / "coder-0.jsonl"
    path.write_text(
        event({"type": "tool_use", "input": {"command": "cat ../.appworld/data/x"}})
    )
    assert "coder-0.jsonl: /.appworld" in contaminated(tmp_path)
    # Library names in tool results or tool inputs are not private data.
    path.write_text(
        event(
            {
                "type": "tool_result",
                "content": "from cz3tools.appworld.trusted import x",
            }
        )
        + event(
            {
                "type": "tool_use",
                "input": {"source": "import cz3tools.appworld.trusted"},
            }
        )
    )
    assert contaminated(tmp_path) == []


def appworld_install():  # type: ignore[no-untyped-def]
    from clauz3_benchmarks.appworld.setup import AppWorldInstall

    install = AppWorldInstall.default()
    if os.environ.get("CZ3BENCH_APPWORLD_TESTS") != "1" or not install.ready():
        pytest.skip("opt-in: needs `cz3bench appworld setup`")
    return install


FAKE = """#!{python}
import json, subprocess, sys
if sys.argv[1:] == ["--version"]:
    print("9.9.9 (Claude Code)"); sys.exit(0)
out = subprocess.run([sys.executable, "appworld_api.py", "supervisor", "complete_task",
    '{{"status": "success", "answer": "wrong"}}'], capture_output=True, text=True)
assert out.returncode == 0, out.stderr
print(json.dumps({{"type": "result", "is_error": False, "result": "Done.",
    "total_cost_usd": 0, "usage": {{}}}}))
"""


def test_baseline_pipeline_uses_appworld_evaluator(tmp_path: Path) -> None:
    install = appworld_install()
    fake = tmp_path / "claude"
    fake.write_text(FAKE.format(python=sys.executable))
    fake.chmod(0o700)
    task = install.task_ids("dev")[0]
    report = run_task(
        AppWorldWorld(task, install),
        tmp_path / "r",
        Config(claude=str(fake), timeout=120),
        "baseline",
    )
    assert report["error"] is None, report["error"]
    evaluation = report["evaluation"]
    assert evaluation["num_tests"] >= 1 and not evaluation["task_success"]
    assert (tmp_path / "r/appworld-evaluation.json").exists()
    project_text = "".join(p.read_text() for p in (tmp_path / "r/project").glob("*"))
    assert "ground_truth" not in project_text


PROGRAM = """import clauz3
from cz3tools.appworld.trusted import contracts as aw
from cz3tools.appworld.trusted.effects import json_get, read_api, write_api
@clauz3.guarantee(aw.only_apps(["supervisor"]))
@clauz3.guarantee(aw.only_write_apis("supervisor", ["complete_task"]))
@clauz3.guarantee(aw.writes_at_most(1))
def main() -> None:
    profile = read_api("supervisor", "show_profile", "{}")
    print("name:", json_get(profile, "first_name"))
    write_api("supervisor", "complete_task", '{"status": "success", "answer": "wrong"}')
"""


def test_clauz3_pipeline_proves_approves_and_calls_appworld(tmp_path: Path) -> None:
    install = appworld_install()
    if os.environ.get("CLAUZ3_BENCHMARK_BROWSER_TESTS") != "1":
        pytest.skip("opt-in Chromium integration")
    from playwright.sync_api import sync_playwright
    from test_browser_integration import fake_claude

    config = Config(timeout=240, claude=str(fake_claude(tmp_path, [PROGRAM], False)))
    task = install.task_ids("dev")[0]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        report = run_task(
            AppWorldWorld(task, install), tmp_path / "r", config, "clauz3", browser
        )
        browser.close()
    assert report["error"] is None, report["error"]
    assert report["approvals"] == 1 and report["failed_proofs_before_first_ok"] == 0
    outcome = report["rounds"][0]["trace"]["outcomes"][0]
    assert outcome["phase"] == "completed", outcome
    assert report["evaluation"]["num_tests"] >= 1


def prove(tmp_path: Path, source: str) -> str:
    """Prove a program against the installed library; no approval service exists,
    so a proved program stops at the approval step and nothing executes."""
    import subprocess

    install_library(str(LIBRARY), into=tmp_path)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUZ3_APPROVAL")}
    result = subprocess.run(
        [sys.executable, "-m", "clauz3", "run"],
        input=source,
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return result.stdout + result.stderr


def test_contracts_prove_a_compliant_program(tmp_path: Path) -> None:
    assert "no approval service configured" in prove(tmp_path, PROGRAM)


@pytest.mark.parametrize(
    "guarantee",
    [
        "aw.read_only()",
        'aw.only_apps(["spotify"])',
        'aw.never_write_api("supervisor", "complete_task")',
        "aw.writes_at_most(0)",
        'aw.only_write_apps(["venmo"])',
    ],
)
def test_contracts_refuse_a_violating_program(tmp_path: Path, guarantee: str) -> None:
    source = PROGRAM.replace("aw.writes_at_most(1)", guarantee)
    output = prove(tmp_path, source)
    assert "failed guarantee" in output, output
    assert "no approval service configured" not in output
