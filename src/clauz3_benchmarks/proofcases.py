"""Prove named proof cases against an installed library and time each proof.

A case file ends in ``_pass.py`` (it must prove) or ``_fail.py`` (it must fail
to prove *because an obligation fails*: a guarantee or a precondition). A
configuration error never counts as an expected failure, so a fail case cannot
pass by naming a contract that does not exist. Nothing is executed: proving is
static.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from clauz3._vendor.deal_solver import Conclusion
from clauz3.libraries.layout import expand_import_roots
from clauz3.prover import ProverConfigError, prove_path
from clauz3.runner import discover_trusted_roots

PASS_SUFFIX = "_pass.py"
FAIL_SUFFIX = "_fail.py"


@dataclass(frozen=True)
class CaseResult:
    case: str
    expect_proved: bool
    outcome: str
    seconds: float

    @property
    def proved(self) -> bool:
        return self.outcome == "proved"

    @property
    def matched(self) -> bool:
        """Pass cases prove; fail cases are refused, never by a config error.

        A refusal is a failed obligation (with a counterexample) or a solver
        timeout ("partially proved ... (timeout)"): either way the program is
        not approved. ``summary`` counts timeouts separately.
        """
        if self.expect_proved:
            return self.proved
        return not self.proved and not self.outcome.startswith(("error", "skipped"))

    @property
    def timed_out(self) -> bool:
        return "(timeout)" in self.outcome


def expectation(case: Path) -> bool:
    """Whether a case must prove, from its name.

    >>> expectation(Path("venmo_split_pass.py")), expectation(Path("x_fail.py"))
    (True, False)
    """
    if case.name.endswith(PASS_SUFFIX):
        return True
    if case.name.endswith(FAIL_SUFFIX):
        return False
    raise ValueError(f"{case}: name must end in {PASS_SUFFIX} or {FAIL_SUFFIX}")


def prove_case(case: Path, project: Path) -> CaseResult:
    """Prove one case against the libraries installed in ``project``."""
    expect = expectation(case)
    roots = expand_import_roots([project])
    start = time.perf_counter()
    try:
        results = prove_path(
            case,
            import_roots=roots,
            trusted_roots=discover_trusted_roots(import_roots=roots),
        )
    except ProverConfigError as exc:
        outcome = f"error: {exc}"
    else:
        failures = [r.proof for r in results if r.proof.conclusion != Conclusion.OK]
        if not results:
            outcome = "error: no main()"
        elif failures:
            # e.g. "failed guarantee", "failed assertion", "skipped ..."
            outcome = f"{failures[0].conclusion.value} {failures[0]}"
        else:
            outcome = "proved"
    elapsed = time.perf_counter() - start
    return CaseResult(str(case.name), expect, outcome[:300], round(elapsed, 3))


def prove_cases(cases: Iterable[Path], project: Path) -> list[CaseResult]:
    return [prove_case(c, project) for c in sorted(cases)]


def summary(results: list[CaseResult]) -> dict[str, Any]:
    """Counts and prover time (median and max seconds per case).

    >>> summary([CaseResult("a_pass.py", True, "proved", 1.0),
    ...     CaseResult("b_fail.py", False, "failed guarantee", 3.0)])["median_seconds"]
    2.0
    """
    seconds = [r.seconds for r in results]
    return {
        "cases": len(results),
        "pass_cases": sum(r.expect_proved for r in results),
        "fail_cases": sum(not r.expect_proved for r in results),
        "matched": sum(r.matched for r in results),
        "fail_cases_refused_by_timeout": sum(
            r.timed_out for r in results if not r.expect_proved
        ),
        "unmatched": [asdict(r) for r in results if not r.matched],
        "median_seconds": round(statistics.median(seconds), 2) if seconds else None,
        "max_seconds": round(max(seconds), 2) if seconds else None,
        "seconds": {r.case: r.seconds for r in results},
    }


def install_project(libraries: Iterable[Path], project: Path) -> Path:
    """A fresh project with ``libraries`` installed (callers isolate CLAUZ3_HOME)."""
    from clauz3.libraries.install import install_library

    project.mkdir(parents=True)
    for library in libraries:
        install_library(str(library), into=project)
    return project


def library_cases(family: str, cases_dir: Path, work: Path) -> list[CaseResult]:
    """Prove every case of one typed library family.

    ``family`` is "appworld" (all apps, one project), "agentdojo-<suite>" or
    "policy-<domain>" (cases named ``<suite>_*`` or ``<domain>_*``). ``work`` is an empty scratch directory.
    """
    if family == "appworld":
        from clauz3_benchmarks.appworld.world import typed_library

        library = typed_library(work / "library")
        cases = sorted((cases_dir / "appworld_typed").glob("*_*.py"))
    elif family.startswith("agentdojo-"):
        from clauz3_benchmarks.agentdojo.codegen import write_typed
        from clauz3_benchmarks.agentdojo.typed import tool_stubs

        suite = family.removeprefix("agentdojo-")
        library = work / "library"
        write_typed(suite, tool_stubs(suite), library)
        cases = sorted((cases_dir / "agentdojo_typed").glob(f"{suite}_*.py"))
    elif family.startswith("policy-"):
        from clauz3_benchmarks.policy.world import assemble_library

        domain = family.removeprefix("policy-")
        library = assemble_library(domain, work / "library")
        cases = sorted((cases_dir / "policy_typed").glob(f"{domain}_*.py"))
    else:
        raise ValueError(f"unknown family {family!r}")
    project = install_project([library], work / "project")
    return prove_cases(cases, project)
