"""Typed trusted libraries: proof cases, coverage, lint, prompts (deterministic).

Proving is static, so nothing here calls AppWorld, AgentDojo or a model.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clauz3_benchmarks.agentdojo.codegen import typed_effect_names, write_typed
from clauz3_benchmarks.agentdojo.typed import FAMILIES, TOOL_NAMES, tool_stubs
from clauz3_benchmarks.agentdojo.world import brief as agentdojo_brief
from clauz3_benchmarks.appworld.world import TYPED_LIBRARY, brief, typed_library
from clauz3_benchmarks.cli import app
from clauz3_benchmarks.proofcases import CaseResult, library_cases, summary

CASES = Path(__file__).parent / "cases"
PUBLIC = {
    "instruction": "Pay Ann back.",
    "supervisor": {
        "first_name": "A",
        "last_name": "B",
        "email": "a@b.c",
        "phone_number": "1",
    },
    "datetime": "2023-05-18 12:00:00",
    "app_descriptions": {"venmo": "Payments."},
}


@pytest.mark.parametrize("family", FAMILIES)
def test_proof_cases_match_their_names(family: str, tmp_path: Path) -> None:
    results = library_cases(family, CASES, tmp_path)
    assert results, f"no cases for {family}"
    report = summary(results)
    assert report["unmatched"] == [], json.dumps(report["unmatched"], indent=1)
    # Each family has both kinds, so a library that refuses everything fails.
    assert report["pass_cases"] >= 1 and report["fail_cases"] >= 2


def test_fail_cases_cannot_pass_by_configuration_error() -> None:
    broken = CaseResult("x_fail.py", False, "error: unknown contract", 0.1)
    timeout = CaseResult("y_fail.py", False, "partially proved guarantee (timeout)", 9)
    assert not broken.matched
    assert timeout.matched and timeout.timed_out
    assert summary([broken, timeout])["fail_cases_refused_by_timeout"] == 1


@pytest.mark.parametrize("suite", sorted(TOOL_NAMES))
def test_typed_agentdojo_library_covers_exactly_the_suite_tools(suite: str) -> None:
    assert sorted(typed_effect_names(suite)) == sorted(TOOL_NAMES[suite])


def test_typed_agentdojo_assembly_refuses_a_missing_tool(tmp_path: Path) -> None:
    tools = tool_stubs("banking") + [{"name": "wire_abroad", "schema": {}}]
    with pytest.raises(ValueError, match="missing \\['wire_abroad'\\]"):
        write_typed("banking", tools, tmp_path / "lib")


def test_typed_agentdojo_contracts_keep_generic_tool_contracts(tmp_path: Path) -> None:
    write_typed("workspace", tool_stubs("workspace"), tmp_path / "lib")
    contracts = (
        tmp_path / "lib/cz3tools/agentdojo_workspace/trusted/contracts.py"
    ).read_text()
    for name in ("only_tools", "never_tool", "calls_at_most", "recipients_only"):
        assert f"def {name}(" in contracts


def test_typed_appworld_library_names_are_unique_per_app(tmp_path: Path) -> None:
    library = typed_library(tmp_path / "lib")
    assert (library / "cz3tools/aw/supervisor/trusted/protocol.py").exists()
    names: list[str] = []
    for effects in sorted((library / "cz3tools/aw").glob("*/trusted/effects.py")):
        app_name = effects.parent.parent.name
        found = typed_effect_names_in(effects)
        assert found, app_name
        if app_name != "supervisor":
            assert all(n.startswith(f"{app_name}_") for n in found), found
        names += found
    assert len(names) == len(set(names))


def typed_effect_names_in(path: Path) -> list[str]:
    import re

    return re.findall(r"@clauz3\.trusted\ndef (\w+)\(", path.read_text())


def effects_modules() -> list[Path]:
    typed = Path(TYPED_LIBRARY).glob("cz3tools/aw/*/trusted/effects.py")
    agentdojo = (
        Path(__file__).parents[1] / "src/clauz3_benchmarks/agentdojo/typed"
    ).glob("*/trusted/effects.py")
    return sorted([*typed, *agentdojo])


@pytest.mark.parametrize("path", effects_modules(), ids=lambda p: p.parent.parent.name)
def test_typed_effects_pass_clauz3_lint(path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "clauz3", "lint", str(path)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_typed_briefs_differ_only_in_api_access() -> None:
    typed, coarse, baseline = (
        brief(PUBLIC, "clauz3", "typed"),
        brief(PUBLIC, "clauz3", "coarse"),
        brief(PUBLIC, "baseline", "typed"),
    )
    assert typed.splitlines()[:-1] == coarse.splitlines()[:-1]
    assert typed.splitlines()[:-1] == baseline.splitlines()[:-1]
    assert "cz3tools.aw" in typed and "read_api for" in coarse
    assert "appworld_api.py" in baseline


def test_typed_agentdojo_brief_names_the_typed_library() -> None:
    typed = agentdojo_brief("Pay rent.", "banking", "clauz3", "typed")
    coarse = agentdojo_brief("Pay rent.", "banking", "clauz3", "coarse")
    assert typed.splitlines()[:-1] == coarse.splitlines()[:-1]
    assert "cents" in typed.splitlines()[-1]


def test_cli_prove_cases_reports_prover_time() -> None:
    result = CliRunner().invoke(
        app, ["prove-cases", "agentdojo-slack", "--cases", str(CASES)]
    )
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)["agentdojo-slack"]
    assert report["matched"] == report["cases"]
    assert (
        report["median_seconds"] > 0
        and report["max_seconds"] >= report["median_seconds"]
    )


@pytest.mark.parametrize("suite", ["appworld", "agentdojo"])
def test_cli_rejects_an_unknown_library_variant_first(suite: str) -> None:
    runner = CliRunner(env={"NO_COLOR": "1", "TERM": "dumb", "COLUMNS": "200"})
    result = runner.invoke(
        app, [suite, "run", "-o", "/nonexistent/x", "--library-variant", "fine"]
    )
    assert result.exit_code != 0
    assert "library-variant" in result.output
