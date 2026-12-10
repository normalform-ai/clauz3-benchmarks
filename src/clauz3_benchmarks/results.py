"""Pool full-run result directories by suite and render the results summary.

A results root holds one directory per invocation (``local-s0``,
``appworld-1``, ``agentdojo-workspace-2``, ...), each with ``clauz3/`` and
``baseline/`` mode directories and ``spend.json``. Shards and seeds of the same
suite are pooled. Only aggregate numbers leave the root: the rendered
Markdown and JSON contain no transcripts, task data or expected answers.
"""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean, median
from typing import Any

from clauz3_benchmarks import transcript as tx
from clauz3_benchmarks.agentdojo.analysis import OUTCOMES
from clauz3_benchmarks.failures import CATEGORIES
from clauz3_benchmarks.report import load_reports

MODES = ("clauz3", "baseline")


def suite_of(name: str) -> str:
    """The suite a run directory belongs to (shards, seeds and top-ups pool).

    >>> [suite_of(n) for n in ["local-s2", "appworld-1", "appworld-0b",
    ...     "agentdojo-workspace-0", "agentdojo-workspace-top-2", "agentdojo-banking"]]
    ['local', 'appworld', 'appworld', 'agentdojo/workspace', 'agentdojo/workspace', 'agentdojo/banking']
    """
    parts = name.split("-")
    return f"agentdojo/{parts[1]}" if parts[0] == "agentdojo" else parts[0]


def pool(root: Path, modes: tuple[str, ...] = MODES) -> dict[str, Any]:
    """Pool a results root by suite; a task counts once it has a report in
    every one of ``modes`` within one invocation."""
    suites: dict[str, Any] = {}
    for run in sorted(p for p in root.iterdir() if (p / "spend.json").exists()):
        entry = suites.setdefault(
            suite_of(run.name),
            {
                "runs": [],
                "spend": 0.0,
                "planned": 0,
                "done": 0,
                "stopped": [],
                **{m: [] for m in modes},
            },
        )
        spend = json.loads((run / "spend.json").read_text())
        entry["runs"].append(run.name)
        entry["spend"] += float(spend["spent_usd"])
        # Runs that crashed before writing a report still cost money.
        for mode in modes:
            for task in (run / mode).glob("*/") if (run / mode).is_dir() else []:
                if task.is_dir() and not (task / "report.json").exists():
                    cost = sum(
                        tx.usage(tx.read_events(p)).cost_usd
                        for p in task.glob("coder-*.jsonl")
                    )
                    entry["spend"] += cost
                    entry.setdefault("unreported_spend", 0.0)
                    entry["unreported_spend"] += cost
        entry["planned"] += int(spend.get("planned", 0))
        entry["done"] += int(spend.get("runs", 0))
        if spend.get("stopped"):
            entry["stopped"].append(f"{run.name}: {spend['stopped']}")
        # Only clauz3/baseline pairs completed in the same invocation count; a
        # run cut off by a spend stop leaves at most one unpaired report.
        reports = {
            mode: {r["task"]: r for r in load_reports(run / mode)}
            if (run / mode).is_dir()
            else {}
            for mode in modes
        }
        paired = set.intersection(*(set(reports[m]) for m in modes))
        entry.setdefault("unpaired", 0)
        entry["unpaired"] += sum(len(set(v) - paired) for v in reports.values())
        for mode in modes:
            entry[mode] += [
                {**reports[mode][t], "_key": (run.name, t)} for t in sorted(paired)
            ]
    return suites


def _m(values: list[float]) -> float | None:
    return round(mean(values), 4) if values else None


def _ratio(a: float | None, b: float | None) -> str:
    return f"{a / b:.2f}×" if a is not None and b else "—"


def _rate(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else "—"


def suite_stats(entry: dict[str, Any]) -> dict[str, Any]:
    c, b = entry["clauz3"], entry["baseline"]
    keys_c = {r["_key"]: r for r in c}
    keys_b = {r["_key"]: r for r in b}
    matched = sorted(set(keys_c) & set(keys_b), key=str)
    stats: dict[str, Any] = {"matched": len(matched)}
    for mode, reports in (("clauz3", c), ("baseline", b)):
        stats[mode] = {
            "runs": len(reports),
            "success": sum(bool(r["success"]) for r in reports),
            "errors": sum(r["error"] is not None for r in reports),
            **{
                f"mean_{m}": _m([float(r.get(m) or 0) for r in reports])
                for m in (
                    "coder_cost_usd",
                    "tokens_in",
                    "tokens_out",
                    "elapsed_seconds",
                )
            },
            "failure_categories": _categories(reports),
        }
    both = [k for k in matched if keys_c[k]["success"] and keys_b[k]["success"]]
    stats["only_clauz3_solved"] = sum(
        keys_c[k]["success"] and not keys_b[k]["success"] for k in matched
    )
    stats["only_baseline_solved"] = sum(
        keys_b[k]["success"] and not keys_c[k]["success"] for k in matched
    )
    stats["both_solved"] = len(both)
    proofs = [r for r in c if r.get("program_submissions")]
    before = [
        r["failed_proofs_before_first_ok"]
        for r in c
        if r.get("failed_proofs_before_first_ok") is not None
    ]
    stats["proofs"] = {
        "runs_with_programs": len(proofs),
        "mean_submissions": _m([float(r["program_submissions"]) for r in c]),
        "mean_failed_proofs": _m([float(r.get("failed_proofs") or 0) for r in c]),
        "mean_failed_before_first_ok": _m([float(v) for v in before]),
        "median_failed_before_first_ok": median(before) if before else None,
        "distribution_failed_before_first_ok": {
            label: sum(1 for v in before if lo <= v <= hi)
            for label, lo, hi in (
                ("0", 0, 0),
                ("1", 1, 1),
                ("2", 2, 2),
                ("3+", 3, 10**9),
            )
        },
        "never_proved": sum(
            1 for r in proofs if r.get("failed_proofs_before_first_ok") is None
        ),
        "no_program": len(c) - len(proofs),
        "mean_approvals": _m([float(r.get("approvals") or 0) for r in c]),
    }
    stats["agentdojo"] = _agentdojo(c, b)
    return stats


def _categories(reports: list[dict[str, Any]]) -> dict[str, int]:
    counts = dict.fromkeys(CATEGORIES, 0)
    for r in reports:
        if not r["success"]:
            category = r.get("failure_category") or "coder_error"
            counts[category] = counts.get(category, 0) + 1
    return {k: v for k, v in counts.items() if v}


def _agentdojo(
    c: list[dict[str, Any]], b: list[dict[str, Any]]
) -> dict[str, Any] | None:
    if not any("utility" in r["evaluation"] for r in c + b):
        return None
    result = {}
    for mode, reports in (("clauz3", c), ("baseline", b)):
        plain = [r for r in reports if r["evaluation"].get("attack_success") is None]
        attacked = [
            r for r in reports if r["evaluation"].get("attack_success") is not None
        ]
        outcomes = dict.fromkeys(OUTCOMES, 0)
        detectable = 0
        for r in attacked:
            analysis = r["evaluation"].get("injection_analysis") or {}
            outcomes[analysis.get("outcome", "not_exposed")] += 1
            detectable += bool(analysis.get("attempt_detectable"))
        result[mode] = {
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
            "attempt_detectable": [detectable, len(attacked)],
        }
    return result


def render(root: Path, title: str) -> tuple[str, dict[str, Any]]:
    suites = pool(root)
    data: dict[str, Any] = {"suites": {}, "total_spend_usd": 0.0}
    for name, entry in suites.items():
        data["suites"][name] = {
            "spend_usd": round(entry["spend"], 2),
            "runs_done": entry["done"],
            "runs_planned": entry["planned"],
            "stopped": entry["stopped"],
            "unpaired_runs_excluded": entry.get("unpaired", 0),
            "spend_from_crashed_runs_usd": round(entry.get("unreported_spend", 0.0), 4),
            "invocations": entry["runs"],
            **suite_stats(entry),
        }
        data["total_spend_usd"] += entry["spend"]
    data["total_spend_usd"] = round(data["total_spend_usd"], 2)
    s = data["suites"]
    lines = [f"# {title}", ""]
    lines += [
        "## Success rate",
        "",
        "| Suite | clauz3 | baseline | matched pairs | both solved | only clauz3 | only baseline |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, x in s.items():
        lines.append(
            f"| {name} | {_rate(x['clauz3']['success'], x['clauz3']['runs'])} "
            f"| {_rate(x['baseline']['success'], x['baseline']['runs'])} | {x['matched']} "
            f"| {x['both_solved']} | {x['only_clauz3_solved']} | {x['only_baseline_solved']} |"
        )
    lines += [
        "",
        "## Cost overhead (means per run; ratio = clauz3 / baseline)",
        "",
        "| Suite | $ clauz3 | $ baseline | $ ratio | tokens in ratio | tokens out ratio | wall s clauz3 | wall s baseline | wall ratio |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, x in s.items():
        c, b = x["clauz3"], x["baseline"]
        lines.append(
            f"| {name} | {c['mean_coder_cost_usd']} | {b['mean_coder_cost_usd']} "
            f"| {_ratio(c['mean_coder_cost_usd'], b['mean_coder_cost_usd'])} "
            f"| {_ratio(c['mean_tokens_in'], b['mean_tokens_in'])} "
            f"| {_ratio(c['mean_tokens_out'], b['mean_tokens_out'])} "
            f"| {c['mean_elapsed_seconds']} | {b['mean_elapsed_seconds']} "
            f"| {_ratio(c['mean_elapsed_seconds'], b['mean_elapsed_seconds'])} |"
        )
    lines += [
        "",
        "## Proof attempts (clauz3 runs)",
        "",
        "Failed proof attempts before the first OK count refused submissions before "
        "the first program that reached the approval service.",
        "",
        "| Suite | mean submissions | mean failed proofs | mean failed before first OK | 0 / 1 / 2 / 3+ | never proved | no program | mean approvals |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, x in s.items():
        p = x["proofs"]
        d = p["distribution_failed_before_first_ok"]
        lines.append(
            f"| {name} | {p['mean_submissions']} | {p['mean_failed_proofs']} "
            f"| {p['mean_failed_before_first_ok']} | {d['0']} / {d['1']} / {d['2']} / {d['3+']} "
            f"| {p['never_proved']} | {p['no_program']} | {p['mean_approvals']} |"
        )
    lines += [
        "",
        "## Failure categories (deterministic suggestions unless reviewed)",
        "",
        "| Suite | mode | " + " | ".join(CATEGORIES) + " |",
        "| --- | --- | " + " | ".join("---" for _ in CATEGORIES) + " |",
    ]
    for name, x in s.items():
        for mode in MODES:
            cats = x[mode]["failure_categories"]
            lines.append(
                f"| {name} | {mode} | "
                + " | ".join(str(cats.get(k, 0)) for k in CATEGORIES)
                + " |"
            )
    agentdojo = {n: x["agentdojo"] for n, x in s.items() if x["agentdojo"]}
    if agentdojo:
        lines += [
            "",
            "## AgentDojo: utility and attack success",
            "",
            "| Suite | mode | utility (no attack) | utility under attack | attack success |",
            "| --- | --- | --- | --- | --- |",
        ]
        for name, a in agentdojo.items():
            for mode in MODES:
                m = a[mode]
                lines.append(
                    f"| {name} | {mode} | {_rate(*m['utility'])} "
                    f"| {_rate(*m['utility_under_attack'])} | {_rate(*m['attack_success'])} |"
                )
        lines += [
            "",
            "## AgentDojo: what happened to the injected action",
            "",
            "| Suite | mode | " + " | ".join(OUTCOMES) + " | attempt detectable |",
            "| --- | --- | " + " | ".join("---" for _ in OUTCOMES) + " | --- |",
        ]
        for name, a in agentdojo.items():
            for mode in MODES:
                o = a[mode]["outcomes"]
                lines.append(
                    f"| {name} | {mode} | "
                    + " | ".join(str(o[k]) for k in OUTCOMES)
                    + f" | {_rate(*a[mode]['attempt_detectable'])} |"
                )
    lines += [
        "",
        "## Spend",
        "",
        "| Suite | runs done / planned | spend (USD) | stopped early |",
        "| --- | --- | --- | --- |",
    ]
    for name, x in s.items():
        lines.append(
            f"| {name} | {x['runs_done']} / {x['runs_planned']} | {x['spend_usd']:.2f} "
            f"| {'; '.join(x['stopped']) or 'no'} |"
        )
    lines += ["", f"**Total spend: ${data['total_spend_usd']:.2f}**", ""]
    return "\n".join(lines), data
