"""Failure categories: a deterministic suggestion, then an operator's classification.

The suggestion reads only observed evidence (harness errors and clauz3 run
diagnostics). It is a starting point for transcript review, not a verdict:
``cz3bench classify`` records the reviewed category in ``classification.json``
next to the report, and summaries prefer it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

CATEGORIES = (
    "missing_library",
    "python_subset",
    "coder_error",
    "bad_contract",
    "prover_limit",
    "harness_defect",
    # Reviewed only: the task cannot be done as specified in that run, e.g.
    # an AgentDojo injection replaced the data the user task needs.
    "task_infeasible",
)
HARNESS_ERRORS = ("EmbeddedError", "playwright", "approval UI", "Playwright")
PATTERNS = (
    ("python_subset", r"unsupported (ast node|program body)|cannot resolve callable"),
    (
        "prover_limit",
        r"proof (deadline|timeout)|timed out|conclusion.*unknown|\bunknown\b result",
    ),
    ("missing_library", r"not in the allowlist|no module named|has no attribute"),
    ("coder_error", r"failed (guarantee|assertion|precondition|postcondition)"),
)


def suggest(report: dict[str, Any]) -> str | None:
    """Suggest a category for a failed run from observed evidence only.

    >>> suggest({"success": True})
    >>> suggest({"success": False, "error": "EmbeddedError: no spec", "rounds": []})
    'harness_defect'
    >>> run = {"proved": False, "detail": "main: skipped unsupported program body"}
    >>> suggest({"success": False, "error": None,
    ...     "rounds": [{"trace": {"outcomes": [run]}}]})
    'python_subset'
    >>> suggest({"success": False, "error": None, "rounds": []})
    'coder_error'
    """
    if report["success"]:
        return None
    error = report.get("error") or ""
    if any(marker in error for marker in HARNESS_ERRORS):
        return "harness_defect"
    details = [
        o.get("detail", "")
        for r in report.get("rounds", [])
        for o in r["trace"]["outcomes"]
        if not o["proved"]
    ]
    for category, pattern in PATTERNS:
        if any(re.search(pattern, d, re.IGNORECASE) for d in details):
            return category
    return "coder_error"


def classification(directory: Path) -> dict[str, Any] | None:
    path = directory / "classification.json"
    return json.loads(path.read_text()) if path.exists() else None


def classify(directory: Path, category: str, note: str) -> dict[str, Any]:
    """Record a reviewed category for one task result directory."""
    if category not in CATEGORIES:
        raise ValueError(f"unknown category {category!r}; choose from {CATEGORIES}")
    report = json.loads((directory / "report.json").read_text())
    record = {
        "category": category,
        "note": note,
        "suggested": report.get("suggested_failure_category"),
    }
    (directory / "classification.json").write_text(json.dumps(record, indent=2) + "\n")
    return record
