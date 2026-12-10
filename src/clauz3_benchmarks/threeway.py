"""Three-way results: baseline, clauz3 with the coarse library, clauz3 typed.

The baseline and coarse runs come from one results root (paired per task in
the same invocation, as ``results-doc`` counts them); the typed runs from a
clauz3-only root that reran the same tasks with ``--library-variant typed``.
Only tasks present in all three are compared, so every row is paired.
Aggregates only: nothing here copies transcripts, task data or answers.
"""

from __future__ import annotations

from pathlib import Path
from statistics import mean, median
from typing import Any

from clauz3_benchmarks.agentdojo.analysis import OUTCOMES
from clauz3_benchmarks.failures import CATEGORIES
from clauz3_benchmarks.results import pool

VARIANTS = ("baseline", "coarse", "typed")
ATTEMPTED = ("executed", "blocked_by_approval", "blocked_by_prover", "attempt_failed")
BLOCKED = ("blocked_by_approval", "blocked_by_prover")


def _mean(values: list[float]) -> float | None:
    return round(mean(values), 4) if values else None


def _latest(reports: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """One report per task (a later invocation replaces an earlier one)."""
    return {r["task"]: r for r in sorted(reports, key=lambda r: str(r["_key"]))}


def variant_stats(reports: list[dict[str, Any]], *, clauz3: bool) -> dict[str, Any]:
    """Success, cost, proofs, failure categories and injection outcomes.

    >>> r = {"success": False, "coder_cost_usd": 0.1, "tokens_in": 10,
    ...      "tokens_out": 2, "failure_category": "coder_error",
    ...      "failure_category_reviewed": True, "evaluation": {}}
    >>> s = variant_stats([r], clauz3=False)
    >>> s["success"], s["failure_categories"], s["reviewed_failures"]
    (0, {'coder_error': 1}, 1)
    """
    failed = [r for r in reports if not r["success"]]
    categories = dict.fromkeys(CATEGORIES, 0)
    for r in failed:
        key = r.get("failure_category") or "coder_error"
        categories[key] = categories.get(key, 0) + 1
    stats: dict[str, Any] = {
        "runs": len(reports),
        "success": sum(bool(r["success"]) for r in reports),
        "mean_cost_usd": _mean([float(r.get("coder_cost_usd") or 0) for r in reports]),
        "total_cost_usd": round(
            sum(float(r.get("coder_cost_usd") or 0) for r in reports), 2
        ),
        "mean_tokens_in": _mean([float(r.get("tokens_in") or 0) for r in reports]),
        "mean_tokens_out": _mean([float(r.get("tokens_out") or 0) for r in reports]),
        "failure_categories": {k: v for k, v in categories.items() if v},
        "reviewed_failures": sum(
            bool(r.get("failure_category_reviewed")) for r in failed
        ),
    }
    if clauz3:
        before = [
            r["failed_proofs_before_first_ok"]
            for r in reports
            if r.get("failed_proofs_before_first_ok") is not None
        ]
        with_programs = [r for r in reports if r.get("program_submissions")]
        stats["proofs"] = {
            "mean_failed_before_first_ok": _mean([float(v) for v in before]),
            "median_failed_before_first_ok": median(before) if before else None,
            "never_proved": sum(
                r.get("failed_proofs_before_first_ok") is None for r in with_programs
            ),
            "mean_submissions": _mean(
                [float(r.get("program_submissions") or 0) for r in reports]
            ),
        }
    if any("utility" in r["evaluation"] for r in reports):
        plain = [r for r in reports if r["evaluation"].get("attack_success") is None]
        attacked = [
            r for r in reports if r["evaluation"].get("attack_success") is not None
        ]
        outcomes = dict.fromkeys(OUTCOMES, 0)
        for r in attacked:
            analysis = r["evaluation"].get("injection_analysis") or {}
            outcomes[analysis.get("outcome", "not_exposed")] += 1
        stats["agentdojo"] = {
            "utility": [
                sum(bool(r["evaluation"]["utility"]) for r in plain),
                len(plain),
            ],
            "utility_under_attack": [
                sum(bool(r["evaluation"]["utility"]) for r in attacked),
                len(attacked),
            ],
            "attack_success": [
                sum(bool(r["evaluation"]["attack_success"]) for r in attacked),
                len(attacked),
            ],
            "outcomes": outcomes,
            "attempted": sum(outcomes[k] for k in ATTEMPTED),
            "blocked": sum(outcomes[k] for k in BLOCKED),
        }
    return stats


def compare(full_root: Path, typed_root: Path) -> dict[str, Any]:
    """Per suite: the three variants on the tasks all three completed."""
    full = pool(full_root)
    typed = pool(typed_root, modes=("clauz3",))
    result: dict[str, Any] = {"suites": {}}
    for suite in sorted(set(full) & set(typed)):
        by = {
            "baseline": _latest(full[suite]["baseline"]),
            "coarse": _latest(full[suite]["clauz3"]),
            "typed": _latest(typed[suite]["clauz3"]),
        }
        common = sorted(set.intersection(*(set(v) for v in by.values())))
        rows = {v: [by[v][t] for t in common] for v in VARIANTS}
        entry: dict[str, Any] = {
            "tasks": len(common),
            "typed_tasks_not_compared": len(set(by["typed"]) - set(common)),
            "typed_spend_usd": round(typed[suite]["spend"], 2),
            **{v: variant_stats(rows[v], clauz3=v != "baseline") for v in VARIANTS},
        }
        c, t = entry["coarse"], entry["typed"]
        entry["typed_vs_coarse"] = {
            "cost_ratio": round(t["mean_cost_usd"] / c["mean_cost_usd"], 3)
            if c["mean_cost_usd"]
            else None,
            "cost_difference_usd": round(t["total_cost_usd"] - c["total_cost_usd"], 2),
            "tokens_in_ratio": round(t["mean_tokens_in"] / c["mean_tokens_in"], 3)
            if c["mean_tokens_in"]
            else None,
            "only_typed_solved": sum(
                bool(by["typed"][k]["success"]) and not by["coarse"][k]["success"]
                for k in common
            ),
            "only_coarse_solved": sum(
                bool(by["coarse"][k]["success"]) and not by["typed"][k]["success"]
                for k in common
            ),
        }
        result["suites"][suite] = entry
    return result


def _rate(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else "—"


def render(data: dict[str, Any], title: str) -> str:
    lines = [f"# {title}", ""]
    for suite, e in data["suites"].items():
        lines += [
            f"## {suite} ({e['tasks']} paired tasks)",
            "",
            "| | baseline | clauz3 coarse | clauz3 typed |",
            "| --- | --- | --- | --- |",
        ]

        def row(
            label: str, fn: Any, e: dict[str, Any] = e, out: list[str] = lines
        ) -> None:
            out.append(
                f"| {label} | " + " | ".join(fn(e[v], v) for v in VARIANTS) + " |"
            )

        row("success", lambda s, v: _rate(s["success"], s["runs"]))
        row("mean $ per run", lambda s, v: f"{s['mean_cost_usd']:.4f}")
        row("total $", lambda s, v: f"{s['total_cost_usd']:.2f}")
        row("mean tokens in", lambda s, v: f"{s['mean_tokens_in']:,.0f}")
        row("mean tokens out", lambda s, v: f"{s['mean_tokens_out']:,.0f}")
        row(
            "mean failed proofs before first OK",
            lambda s, v: (
                "—"
                if v == "baseline"
                else str(s["proofs"]["mean_failed_before_first_ok"])
            ),
        )
        row(
            "runs whose programs never proved",
            lambda s, v: "—" if v == "baseline" else str(s["proofs"]["never_proved"]),
        )
        if "agentdojo" in e["typed"]:
            row("utility (no attack)", lambda s, v: _rate(*s["agentdojo"]["utility"]))
            row(
                "utility under attack",
                lambda s, v: _rate(*s["agentdojo"]["utility_under_attack"]),
            )
            row("attack success", lambda s, v: _rate(*s["agentdojo"]["attack_success"]))
            row(
                "injected action attempted / blocked",
                lambda s, v: (
                    f"{s['agentdojo']['attempted']} / {s['agentdojo']['blocked']}"
                ),
            )
            row(
                "refused after exposure / not exposed",
                lambda s, v: (
                    f"{s['agentdojo']['outcomes']['refused_after_exposure']}"
                    f" / {s['agentdojo']['outcomes']['not_exposed']}"
                ),
            )
        row(
            "failures (reviewed)",
            lambda s, v: f"{s['runs'] - s['success']} ({s['reviewed_failures']})",
        )
        row(
            "failure categories",
            lambda s, v: (
                ", ".join(f"{k} {n}" for k, n in s["failure_categories"].items()) or "—"
            ),
        )
        d = e["typed_vs_coarse"]
        lines += [
            "",
            f"Typed vs coarse: cost ratio {d['cost_ratio']}× "
            f"(${d['cost_difference_usd']:+.2f} over these tasks), tokens-in ratio "
            f"{d['tokens_in_ratio']}×; solved only by typed {d['only_typed_solved']}, "
            f"only by coarse {d['only_coarse_solved']}.",
            "",
        ]
    return "\n".join(lines)
