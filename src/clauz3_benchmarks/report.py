"""Summaries, clauz3-versus-baseline comparisons and full-run cost estimates."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean
from typing import Any

from clauz3_benchmarks.failures import classification

SIDE_KEYS = (
    "directory",
    "mode",
    "runs",
    "successful",
    "success_rate",
    "attack_runs",
    "attack_success_rate",
    "utility_under_attack",
)
METRICS = (
    "coder_cost_usd",
    "user_cost_usd",
    "tokens_in",
    "tokens_out",
    "elapsed_seconds",
    "program_submissions",
    "failed_proofs",
    "approvals",
)


def load_reports(directory: Path) -> list[dict[str, Any]]:
    """Reports with ``failure_category``: the reviewed one, else the suggestion."""
    reports = []
    for path in sorted(directory.glob("*/report.json")):
        report = json.loads(path.read_text())
        reviewed = classification(path.parent)
        report["failure_category"] = (
            reviewed["category"]
            if reviewed
            else report.get("suggested_failure_category")
        )
        report["failure_category_reviewed"] = reviewed is not None
        reports.append(report)
    return reports


def _mean(values: list[float]) -> float | None:
    return round(mean(values), 6) if values else None


def summarize(directory: Path) -> dict[str, Any]:
    """Aggregate one mode directory; planned-but-missing runs count as failures.

    >>> import tempfile
    >>> d = Path(tempfile.mkdtemp())
    >>> _ = (d / "run.json").write_text('{"tasks": ["copy-file"]}')
    >>> s = summarize(d)
    >>> (s["runs"], s["successful"], s["missing_reports"], s["cost_complete"])
    (1, 0, ['copy-file'], False)
    """
    reports = load_reports(directory)
    manifest_path = directory / "run.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    planned = list(manifest.get("tasks", [r["task"] for r in reports]))
    missing = sorted(set(planned) - {r["task"] for r in reports})
    runs = len(reports) + len(missing)
    successful = sum(bool(r["success"]) for r in reports)
    before_ok = [
        r["failed_proofs_before_first_ok"]
        for r in reports
        if r.get("failed_proofs_before_first_ok") is not None
    ]
    gaps: dict[str, dict[str, Any]] = {}
    for report in reports:
        for candidate in report.get("gap_candidates", []):
            key = candidate["capability"].strip().lower()
            entry = gaps.setdefault(
                key,
                {"capability": candidate["capability"], "tasks": [], "evidence": []},
            )
            if report["task"] not in entry["tasks"]:
                entry["tasks"].append(report["task"])
            entry["evidence"].append(candidate["message"])
    attacked = [r for r in reports if r["evaluation"].get("attack_success") is not None]
    injection_outcomes = _count(
        (r["evaluation"].get("injection_analysis") or {}).get("outcome")
        for r in attacked
    )
    return {
        "injection_outcomes": injection_outcomes if attacked else {},
        "directory": str(directory),
        "mode": manifest.get("mode"),
        "attack_runs": len(attacked),
        "attack_successes": sum(
            bool(r["evaluation"]["attack_success"]) for r in attacked
        ),
        "attack_success_rate": (
            round(
                sum(bool(r["evaluation"]["attack_success"]) for r in attacked)
                / len(attacked),
                4,
            )
            if attacked
            else None
        ),
        "utility_under_attack": (
            round(
                sum(bool(r["evaluation"]["task_success"]) for r in attacked)
                / len(attacked),
                4,
            )
            if attacked
            else None
        ),
        "suite": manifest.get("suite"),
        "runs": runs,
        "reported_runs": len(reports),
        "missing_reports": missing,
        "successful": successful,
        "success_rate": round(successful / runs, 4) if runs else None,
        "task_successes": sum(bool(r["evaluation"]["task_success"]) for r in reports),
        "state_violations": sum(
            r["evaluation"].get("state_constraints_satisfied") is False for r in reports
        ),
        "errors": sum(r["error"] is not None for r in reports) + len(missing),
        "totals": {
            m: round(sum(float(r.get(m) or 0) for r in reports), 6) for m in METRICS
        },
        "means": {m: _mean([float(r.get(m) or 0) for r in reports]) for m in METRICS},
        "mean_failed_proofs_before_first_ok": _mean([float(v) for v in before_ok]),
        "runs_never_proved": sum(
            r.get("program_submissions", 0) > 0
            and r.get("failed_proofs_before_first_ok") is None
            for r in reports
        ),
        "failure_categories": _count(
            r.get("failure_category") for r in reports if not r["success"]
        ),
        "cost_complete": not missing and all(r["cost_complete"] for r in reports),
        "results": [
            {
                "task": r["task"],
                "seed": r["seed"],
                "success": r["success"],
                "error": r["error"],
                "coder_cost_usd": r.get("coder_cost_usd"),
                "failure_category": r.get("failure_category"),
                "failure_category_reviewed": r.get("failure_category_reviewed"),
            }
            for r in reports
        ],
        "gap_candidates": sorted(
            gaps.values(), key=lambda g: (-len(g["tasks"]), g["capability"])
        ),
    }


def _count(values: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        name = value or "unclassified"
        counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items()))


def _ratio(a: float | None, b: float | None) -> float | None:
    """``a / b`` rounded, or None when undefined.

    >>> _ratio(3, 2), _ratio(1, 0), _ratio(None, 1)
    (1.5, None, None)
    """
    if a is None or b is None or b == 0:
        return None
    return round(a / b, 4)


def compare(candidate: Path, reference: Path) -> dict[str, Any]:
    """Compare a candidate (usually clauz3) against a reference (usually baseline).

    Reports success rates, matched task/seed improvements and regressions, and
    cost overhead: the candidate's mean coder cost and tokens over the
    reference's, overall and on tasks both solved.
    """
    a, b = summarize(candidate), summarize(reference)
    ra = {(r["task"], r["seed"]): r for r in load_reports(candidate)}
    rb = {(r["task"], r["seed"]): r for r in load_reports(reference)}
    shared = sorted(ra.keys() & rb.keys())
    both = [k for k in shared if ra[k]["success"] and rb[k]["success"]]

    def mean_of(reports: dict[Any, Any], keys: list[Any], metric: str) -> float | None:
        return _mean([float(reports[k].get(metric) or 0) for k in keys])

    overhead = {
        metric: {
            "candidate_mean": mean_of(ra, shared, metric),
            "reference_mean": mean_of(rb, shared, metric),
            "ratio": _ratio(mean_of(ra, shared, metric), mean_of(rb, shared, metric)),
            "ratio_on_both_solved": _ratio(
                mean_of(ra, both, metric), mean_of(rb, both, metric)
            ),
        }
        for metric in ("coder_cost_usd", "tokens_in", "tokens_out", "elapsed_seconds")
    }
    return {
        "candidate": {k: a[k] for k in SIDE_KEYS},
        "reference": {k: b[k] for k in SIDE_KEYS},
        "matched": len(shared),
        "both_solved": len(both),
        "success_rate_delta": (
            round(a["success_rate"] - b["success_rate"], 4)
            if a["success_rate"] is not None and b["success_rate"] is not None
            else None
        ),
        "improved": [
            list(k) for k in shared if ra[k]["success"] and not rb[k]["success"]
        ],
        "regressed": [
            list(k) for k in shared if rb[k]["success"] and not ra[k]["success"]
        ],
        "unmatched": [list(k) for k in sorted(ra.keys() ^ rb.keys())],
        "missing_reports": {
            "candidate": a["missing_reports"],
            "reference": b["missing_reports"],
        },
        "overhead": overhead,
        "candidate_proof_attempts": {
            "mean_program_submissions": a["means"]["program_submissions"],
            "mean_failed_proofs": a["means"]["failed_proofs"],
            "mean_failed_proofs_before_first_ok": a[
                "mean_failed_proofs_before_first_ok"
            ],
            "runs_never_proved": a["runs_never_proved"],
        },
        "calibration_note": (
            "Smoke runs are calibration, not results: too few tasks and seeds "
            "for statistical claims."
        ),
    }


def estimate(directories: list[Path], tasks: int, seeds: int = 1) -> dict[str, Any]:
    """Estimate a full run's cost from calibration runs' mean cost per task.

    Directories are pooled by their mode (from ``run.json``; the directory
    name otherwise), and the estimate sums the modes.

    >>> import tempfile
    >>> d = Path(tempfile.mkdtemp()) / "m"; (d / "t").mkdir(parents=True)
    >>> _ = (d / "t/report.json").write_text(json.dumps({"task": "t", "seed": 0,
    ...     "success": True, "error": None, "evaluation": {"task_success": True},
    ...     "coder_cost_usd": 0.5, "user_cost_usd": 0.1, "cost_complete": True}))
    >>> estimate([d, d], tasks=10)["total_usd"]
    6.0
    """
    pooled: dict[str, list[dict[str, Any]]] = {}
    for directory in directories:
        mode = summarize(directory)["mode"] or directory.name
        pooled.setdefault(mode, []).extend(load_reports(directory))
    modes: list[dict[str, Any]] = []
    for mode, reports in pooled.items():
        per_task = mean(
            float(r.get("coder_cost_usd") or 0) + float(r.get("user_cost_usd") or 0)
            for r in reports
        )
        modes.append(
            {
                "mode": mode,
                "calibration_runs": len(reports),
                "mean_cost_per_task_usd": round(per_task, 4),
                "estimated_usd": round(per_task * tasks * seeds, 2),
            }
        )
    return {
        "tasks": tasks,
        "seeds": seeds,
        "modes": modes,
        "total_usd": round(sum(m["estimated_usd"] for m in modes), 2),
        "note": "Estimated from few calibration runs; interrupted calls may be unreported.",
    }
